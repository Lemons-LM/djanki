"""Tests for paragraph editing locks."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.exceptions import (
    ContentValidationError,
    ParagraphLocked,
    PermissionDenied,
)
from apps.core.models.paragraph_lock import ParagraphLock
from apps.core.services.locks import (
    active_paragraph_locks,
    claim_paragraph_lock,
    locked_paragraph_conflicts,
    release_paragraph_lock,
)
from apps.core.services.pages import edit_page
from tests.factories import make_page, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def paragraph_page(user):
    """Create a three-paragraph page."""
    return make_page(title="Lock Page", main="A\n\nB\n\nC", author=user)


@pytest.fixture
def second_user(db):
    """Create a second privileged editor."""
    return make_user(username="carol", superuser=True, is_staff=True)


def test_claim_creates_active_lock(paragraph_page, user):
    """A claim anchors the paragraph content and shows up as active."""
    revid = paragraph_page.current_revision_id
    lock = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=revid,
    )
    assert lock.paragraph_index == 1
    assert lock.base_revid == revid
    assert lock.is_active
    active = active_paragraph_locks(paragraph_page)
    assert [item.paragraph_index for item in active] == [1]
    assert active[0].holder == user


def test_claim_requires_current_base_revid(paragraph_page, user):
    """Locks must be claimed against the page's current revision."""
    with pytest.raises(ContentValidationError):
        claim_paragraph_lock(
            page_id=paragraph_page.pk,
            holder=user,
            paragraph_index=0,
            base_revid=paragraph_page.current_revision_id + 100,
        )


def test_claim_rejects_out_of_range_index(paragraph_page, user):
    """Paragraph indices beyond the current text are rejected."""
    with pytest.raises(ContentValidationError):
        claim_paragraph_lock(
            page_id=paragraph_page.pk,
            holder=user,
            paragraph_index=9,
            base_revid=paragraph_page.current_revision_id,
        )


def test_claim_conflicts_with_foreign_lock(paragraph_page, user, second_user):
    """A second editor cannot claim a live lock held by someone else."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    with pytest.raises(ParagraphLocked) as excinfo:
        claim_paragraph_lock(
            page_id=paragraph_page.pk,
            holder=second_user,
            paragraph_index=1,
            base_revid=paragraph_page.current_revision_id,
        )
    assert excinfo.value.details["locks"][0]["holder_name"] == user.username


def test_reclaim_by_same_holder_refreshes(paragraph_page, user):
    """Re-claiming by the holder refreshes the TTL instead of conflicting."""
    revid = paragraph_page.current_revision_id
    first = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=revid,
        ttl_seconds=60,
    )
    second = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=revid,
        ttl_seconds=120,
    )
    assert second.pk == first.pk
    assert second.expires_at > first.expires_at


def test_claim_ttl_is_capped(paragraph_page, user):
    """Requested TTLs above the ceiling are clamped."""
    lock = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=0,
        base_revid=paragraph_page.current_revision_id,
        ttl_seconds=999_999,
    )
    assert (lock.expires_at - lock.acquired_at).total_seconds() <= 3600


def test_claim_after_release(paragraph_page, user, second_user):
    """A released paragraph can be claimed by another editor."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    release_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
    )
    lock = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=second_user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    assert lock.holder == second_user


def test_release_by_other_editor_denied(paragraph_page, user, plain_user):
    """Only the holder (or a superuser) may release a lock."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    with pytest.raises(PermissionDenied):
        release_paragraph_lock(
            page_id=paragraph_page.pk,
            holder=plain_user,
            paragraph_index=1,
        )
    release_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,  # superuser force-release succeeds
        paragraph_index=1,
    )
    assert active_paragraph_locks(paragraph_page) == []


def test_expired_lock_allows_reclaim(paragraph_page, user, second_user):
    """Expired locks are voided lazily and no longer block claims."""
    lock = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    ParagraphLock.objects.filter(pk=lock.pk).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    reclaimed = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=second_user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    assert reclaimed.holder == second_user


def test_lock_voids_when_paragraph_content_changes(paragraph_page, user, second_user):
    """Editing the locked paragraph's text elsewhere voids the lock anchor."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    edit_page(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=paragraph_page.current_revision_id,
        main="A\n\nB changed\n\nC",
    )
    # The old lock's anchor no longer matches; the paragraph is claimable again.
    paragraph_page.refresh_from_db()
    lock = claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=second_user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    assert lock.holder == second_user


def test_lock_survives_unrelated_page_edits(paragraph_page, user, second_user):
    """Editing other paragraphs keeps the lock valid across a page advance."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    edit_page(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=paragraph_page.current_revision_id,
        main="A\n\nB\n\nC changed",
    )
    active = active_paragraph_locks(paragraph_page)
    assert [item.paragraph_index for item in active] == [1]
    conflicts = locked_paragraph_conflicts(
        page=paragraph_page,
        actor=second_user,
        paragraph_indices=[1],
    )
    assert len(conflicts) == 1


def test_locked_paragraph_conflicts_shape(paragraph_page, user, second_user):
    """Insertions never conflict; the holder's own lock does not block."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=second_user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    conflicts = locked_paragraph_conflicts(
        page=paragraph_page,
        actor=user,
        paragraph_indices=[0, 1, 2],
    )
    assert [item["paragraph_index"] for item in conflicts] == [1]
    # The holder itself is not blocked.
    assert (
        locked_paragraph_conflicts(
            page=paragraph_page,
            actor=second_user,
            paragraph_indices=[1],
        )
        == []
    )


def test_claim_requires_edit_permission(paragraph_page, plain_user):
    """Users without the edit permission cannot claim locks."""
    with pytest.raises(PermissionDenied):
        claim_paragraph_lock(
            page_id=paragraph_page.pk,
            holder=plain_user,
            paragraph_index=0,
            base_revid=paragraph_page.current_revision_id,
        )
