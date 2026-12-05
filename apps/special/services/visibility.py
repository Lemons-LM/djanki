"""Visibility filters shared by the special-page listings."""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet

from apps.core.permissions import can_review_suppressed, can_view_deleted


def apply_visibility(user: Any, queryset: QuerySet, *, lookup: str = "") -> QuerySet:
    """Filter a page-based queryset the same way ``visible_pages`` does.

    ``lookup`` is the relation path to the page when the queryset starts at another
    model (``"page"`` for titles, categories and protections).
    """
    prefix = f"{lookup}__" if lookup else ""
    if not can_view_deleted(user):
        queryset = queryset.filter(**{f"{prefix}is_suppressed": False})
    if not can_review_suppressed(user):
        queryset = queryset.filter(
            Q(**{f"{prefix}current_revision__isnull": True})
            | Q(**{f"{prefix}current_revision__suppressed": False})
        )
    return queryset
