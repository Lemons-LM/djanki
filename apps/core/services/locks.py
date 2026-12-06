"""Paragraph editing locks: claim, release, and submit-time enforcement.

Locks anchor to paragraph content (``base_revid`` + paragraph sha1 at claim time),
stay valid across page advances while the paragraph text is unchanged, and void
automatically once the paragraph content changes. Expired locks are voided lazily
on every read or claim.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Iterable

from django.db import transaction
from django.utils import timezone

from common.utils import actor_name
from apps.core.constants import (
    PARAGRAPH_LOCK_DEFAULT_TTL_SECONDS,
    PARAGRAPH_LOCK_MAX_TTL_SECONDS,
)
from apps.core.exceptions import (
    ContentValidationError,
    PageNotFound,
    ParagraphLocked,
    PermissionDenied,
    RevisionStateError,
)
from apps.core.models.page import Page
from apps.core.models.paragraph_lock import ParagraphLock
from apps.core.permissions import can_reuse_current_content, require
from apps.core.services.content import content_sha1
from apps.core.services.paragraphs import split_paragraph_segments
from apps.core.services.revisions import get_revision_state


def _lock_payload(lock: ParagraphLock) -> dict:
    """Return the API-facing summary of one lock."""
    return {
        "paragraph_index": lock.paragraph_index,
        "holder_name": lock.holder_name,
        "base_revid": lock.base_revid,
        "acquired_at": lock.acquired_at,
        "expires_at": lock.expires_at,
    }


def _purge_expired(page_id: int | None = None) -> None:
    """Void expired-but-unreleased locks so they stop blocking new claims."""
    now = timezone.now()
    queryset = ParagraphLock.objects.filter(
        released_at__isnull=True,
        expires_at__lte=now,
    )
    if page_id is not None:
        queryset = queryset.filter(page_id=page_id)
    queryset.update(released_at=now)


def active_paragraph_locks(page: Page) -> list[ParagraphLock]:
    """Return the active (unreleased, unexpired) locks for a page.

    Expired locks on the page are voided first, so the result never contains
    stale claims.
    """
    _purge_expired(page.pk)
    return list(
        ParagraphLock.objects.filter(page=page, released_at__isnull=True).select_related("holder")
    )


def _current_paragraph_sha1(page: Page, paragraph_index: int) -> str:
    """Hash the paragraph at ``paragraph_index`` in the page's current revision."""
    if page.current_revision_id is None:
        raise RevisionStateError("The page has no current revision")
    current = page.current_revision
    if current is None:
        raise RevisionStateError("The page has no current revision")
    state = get_revision_state(current)
    segments = split_paragraph_segments(state["main"].text)
    if not 0 <= paragraph_index < len(segments):
        raise ContentValidationError(
            "Paragraph index out of range",
            details={"index": paragraph_index, "paragraph_count": len(segments)},
        )
    return content_sha1(segments[paragraph_index].text)


def claim_paragraph_lock(
    *,
    page_id: int,
    holder,
    paragraph_index: int,
    base_revid: int,
    ttl_seconds: int | None = None,
    ip: str | None = None,
) -> ParagraphLock:
    """Claim an exclusive editing lock on one paragraph.

    Locks must be claimed against the page's current revision: the paragraph's
    content at claim time becomes the lock's anchor. Re-claiming by the same
    holder refreshes the TTL; claiming over a live foreign lock raises
    :class:`ParagraphLocked`, while a stale anchor (paragraph changed since the
    claim) voids the old lock instead.
    """
    ttl_seconds = PARAGRAPH_LOCK_DEFAULT_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    ttl_seconds = max(1, min(ttl_seconds, PARAGRAPH_LOCK_MAX_TTL_SECONDS))

    with transaction.atomic():
        try:
            page = Page.objects.select_for_update().get(pk=page_id)
        except Page.DoesNotExist as exc:
            raise PageNotFound(details={"page_id": page_id}) from exc

        require(holder, "edit", page)
        if page.is_deleted or page.is_suppressed:
            raise PermissionDenied("Cannot edit a deleted or suppressed page")
        if not can_reuse_current_content(holder, page):
            raise PermissionDenied("Cannot edit a page whose current revision is suppressed")
        if page.current_revision_id is None:
            raise RevisionStateError("The page has no current revision")
        if base_revid != page.current_revision_id:
            raise ContentValidationError(
                "Locks must be claimed against the current revision",
                details={"base_revid": base_revid, "current_revid": page.current_revision_id},
            )

        paragraph_sha1 = _current_paragraph_sha1(page, paragraph_index)
        _purge_expired(page.pk)
        now = timezone.now()
        existing = (
            ParagraphLock.objects.filter(
                page=page,
                paragraph_index=paragraph_index,
                released_at__isnull=True,
            )
            .select_for_update()
            .first()
        )
        if existing is not None:
            if existing.paragraph_sha1 != paragraph_sha1:
                # The paragraph content moved on since the claim: the lock is void.
                existing.released_at = now
                existing.save(update_fields=["released_at"])
            elif existing.holder_id == holder.pk:
                existing.base_revid = base_revid
                existing.paragraph_sha1 = paragraph_sha1
                existing.expires_at = now + timedelta(seconds=ttl_seconds)
                existing.save(update_fields=["base_revid", "paragraph_sha1", "expires_at"])
                return existing
            else:
                raise ParagraphLocked(
                    details={
                        "page_id": page.pk,
                        "paragraph_index": paragraph_index,
                        "current_revid": page.current_revision_id,
                        "locks": [_lock_payload(existing)],
                    }
                )

        return ParagraphLock.objects.create(
            page=page,
            paragraph_index=paragraph_index,
            paragraph_sha1=paragraph_sha1,
            base_revid=base_revid,
            holder=holder,
            holder_name=actor_name(holder),
            holder_ip=ip,
            acquired_at=now,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )


def release_paragraph_lock(*, page_id: int, holder, paragraph_index: int) -> None:
    """Release the caller's lock on one paragraph (superusers may force-release)."""
    with transaction.atomic():
        try:
            page = Page.objects.select_for_update().get(pk=page_id)
        except Page.DoesNotExist as exc:
            raise PageNotFound(details={"page_id": page_id}) from exc
        _purge_expired(page.pk)
        lock = ParagraphLock.objects.filter(
            page=page,
            paragraph_index=paragraph_index,
            released_at__isnull=True,
        ).first()
        if lock is None:
            raise ContentValidationError(
                "No active lock on this paragraph",
                details={"paragraph_index": paragraph_index},
            )
        if lock.holder_id != holder.pk and not getattr(holder, "is_superuser", False):
            raise PermissionDenied("Only the lock holder may release a paragraph lock")
        lock.released_at = timezone.now()
        lock.save(update_fields=["released_at"])


def locked_paragraph_conflicts(
    *,
    page: Page,
    actor,
    paragraph_indices: Iterable[int],
) -> list[dict]:
    """Return lock payloads for paragraphs ``actor`` may not change.

    A lock blocks only when it is active, held by someone else, and its anchor
    still matches the paragraph's current content; content that moved on voids
    the lock. Callers pass the indices of modify/delete operations — insertions
    never conflict with a lock.
    """
    locks = active_paragraph_locks(page)
    if not locks:
        return []
    if page.current_revision_id is None:
        raise RevisionStateError("The page has no current revision")
    current = page.current_revision
    if current is None:
        raise RevisionStateError("The page has no current revision")
    state = get_revision_state(current)
    segments = split_paragraph_segments(state["main"].text)
    sha1_by_index = {index: content_sha1(segment.text) for index, segment in enumerate(segments)}

    conflicts: list[dict] = []
    for index in paragraph_indices:
        if index not in sha1_by_index:
            continue
        for lock in locks:
            if lock.paragraph_index != index:
                continue
            if lock.holder_id == actor.pk:
                continue
            if lock.paragraph_sha1 != sha1_by_index[index]:
                continue
            conflicts.append(_lock_payload(lock))
    return conflicts
