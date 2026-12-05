"""Operation-log persistence and query helpers."""

from __future__ import annotations

from datetime import datetime

from django.db.models import QuerySet

from apps.core.permissions import can_view_deleted
from apps.special.models import OperationLog
from common.utils import actor_name

DELETE_EVENTS = frozenset({"page.deleted", "page.restored"})
"""Operation events that reveal deleted content and require the review right."""


def record_operation(
    *,
    event: str,
    target_type: str,
    target_id: int | None,
    actor,
    target_title: str = "",
    reason: str = "",
    details: dict[str, object] | None = None,
) -> None:
    """Persist one operation event from the core hook registry."""
    OperationLog.objects.create(
        event=event,
        target_type=target_type,
        target_id=target_id,
        target_title=target_title,
        actor=actor,
        actor_name=actor_name(actor),
        reason=reason,
        details=details or {},
    )


def operation_history(
    *,
    target_type: str | None = None,
    target_id: int | None = None,
    event: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> QuerySet[OperationLog]:
    """Return newest operations, optionally filtered by target, event and time."""
    queryset = OperationLog.objects.select_related("actor").order_by("-created_at", "-pk")
    if target_type:
        queryset = queryset.filter(target_type=target_type)
    if target_id is not None:
        queryset = queryset.filter(target_id=target_id)
    if event:
        queryset = queryset.filter(event=event)
    if since is not None:
        queryset = queryset.filter(created_at__gte=since)
    if until is not None:
        queryset = queryset.filter(created_at__lte=until)
    return queryset


def visible_operation_history(user, **filters) -> QuerySet[OperationLog]:
    """Return history with delete/restore events hidden from unauthorized callers."""
    queryset = operation_history(**filters)
    if not can_view_deleted(user):
        queryset = queryset.exclude(event__in=DELETE_EVENTS)
    return queryset
