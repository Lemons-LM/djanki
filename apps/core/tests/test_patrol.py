"""Tests for revision patrol and autopatrol."""

import pytest
from django.contrib.auth.models import Group

from apps.core.exceptions import PermissionDenied
from apps.core.services.pages import create_page
from apps.core.services.patrol import author_is_autopatrolled, patrol_revision
from apps.special.models import OperationLog
from apps.user.services.blocks import block_user

pytestmark = pytest.mark.django_db


def test_autopatrolled_authors_create_patrolled_revisions(user, plain_user):
    """Superusers/autopatrollers skip the queue; regular editors do not."""
    plain_user.groups.add(Group.objects.get(name="user"))
    patrolled = create_page(title="Trusted", main_content="x", author=user).value
    pending = create_page(title="Newcomer", main_content="x", author=plain_user).value
    assert patrolled.current_revision is not None
    assert pending.current_revision is not None

    assert author_is_autopatrolled(user) is True
    assert author_is_autopatrolled(plain_user) is False
    assert patrolled.current_revision.patrolled is True
    assert pending.current_revision.patrolled is False


def test_patrol_requires_permission_and_is_idempotent(user, plain_user):
    """A privileged user can mark a revision patrolled once."""
    plain_user.groups.add(Group.objects.get(name="user"))
    revision = create_page(
        title="Pending", main_content="x", author=plain_user
    ).value.current_revision
    assert revision is not None

    with pytest.raises(PermissionDenied):
        patrol_revision(revision_id=revision.pk, actor=plain_user)

    updated = patrol_revision(revision_id=revision.pk, actor=user)
    assert updated.patrolled is True
    assert updated.patrolled_by_name == user.username
    assert OperationLog.objects.filter(event="page.patrolled").count() == 1

    patrol_revision(revision_id=revision.pk, actor=user)
    assert OperationLog.objects.filter(event="page.patrolled").count() == 1


def test_blocked_patroller_is_refused(user, plain_user):
    """A blocked administrator cannot patrol."""
    from django.contrib.auth import get_user_model

    plain_user.groups.add(Group.objects.get(name="user"))
    revision = create_page(
        title="Blocked Patrol", main_content="x", author=plain_user
    ).value.current_revision
    assert revision is not None
    blocker = get_user_model().objects.create_superuser(
        username="blocker", password="test-password"
    )
    block_user(target=user, blocked_by=blocker, reason="test")

    with pytest.raises(PermissionDenied):
        patrol_revision(revision_id=revision.pk, actor=user)
