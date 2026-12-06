"""Revision patrol: marking new edits as reviewed."""

from __future__ import annotations

from django.utils import timezone

from apps.core.exceptions import PermissionDenied, RevisionNotFound
from apps.core.hooks import emit_operation
from apps.core.models.revision import Revision
from apps.core.permissions import can_review_suppressed, require
from common.utils import actor_name


def author_is_autopatrolled(author) -> bool:
    """Return whether ``author``'s edits should be patrolled automatically."""
    if author is None or not getattr(author, "pk", None):
        return False
    return bool(
        getattr(author, "is_superuser", False) or author.has_perm("core.autopatrol_revision")
    )


def patrol_revision(*, revision_id: int, actor, patrolled: bool = True) -> Revision:
    """Set the patrol flag on one revision.

    Requires ``core.patrol_revision``. Supressed revisions can only be patrolled
    by callers allowed to review suppression. Repeating the same state is a no-op
    and writes no operation-log row.

    Raises:
        RevisionNotFound: If ``revision_id`` does not exist.
        PermissionDenied: If the actor may not patrol this revision.
    """
    require(actor, "patrol")
    try:
        revision = Revision.objects.select_related("page").get(pk=revision_id)
    except Revision.DoesNotExist as exc:
        raise RevisionNotFound(details={"revid": revision_id}) from exc

    if revision.suppressed and not can_review_suppressed(actor):
        raise PermissionDenied(details={"revision_id": revision_id, "action": "patrol"})
    if revision.patrolled == patrolled:
        return revision

    revision.patrolled = patrolled
    if patrolled:
        revision.patrolled_by = actor
        revision.patrolled_by_name = actor_name(actor)
        revision.patrolled_at = timezone.now()
    else:
        revision.patrolled_by = None
        revision.patrolled_by_name = ""
        revision.patrolled_at = None
    revision.save(update_fields=["patrolled", "patrolled_by", "patrolled_by_name", "patrolled_at"])
    emit_operation(
        "page.patrolled",
        target_type="revision",
        target_id=revision.pk,
        actor=actor,
        target_title=revision.page.primary_title or "",
        details={"revision_id": revision.pk, "patrolled": patrolled},
    )
    return revision
