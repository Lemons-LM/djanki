"""Read-only category binding queries for API, admin and future category pages."""

from __future__ import annotations

from django.db.models import OuterRef, Q, QuerySet, Subquery, Value
from django.db.models.functions import Coalesce, Lower, NullIf

from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import CATEGORY
from apps.core.selectors import active_primary_bindings_prefetch
from apps.property.models.category import CategoryBinding


def _effective_sort_key() -> Coalesce:
    """Return an expression ordering members by sort key, then member title.

    Rows written before sort keys existed have ``sort_key == ""``; the member's
    active primary title is the fallback so upgraded databases order correctly
    without a rebuild.
    """
    primary_title = Subquery(
        TitleBinding.objects.filter(
            page=OuterRef("page"),
            is_primary=True,
            released_at__isnull=True,
        ).values("display_title")[:1]
    )
    return Coalesce(
        NullIf("sort_key", Value("")),
        primary_title,
        "display_title",
    )


def category_members(
    normalized_title: str,
    *,
    namespace: int = CATEGORY,
    include_deleted_pages: bool = False,
    hide_suppressed_revisions: bool = True,
) -> QuerySet[CategoryBinding]:
    """Return active bindings for one category, i.e. its current members.

    The category title is namespace-aware: callers pass the normalized key from
    ``normalize_title(raw, CATEGORY)``. Suppressed pages and pages whose current
    revision is suppressed stay hidden unless the caller opts in; deleted pages can
    be included explicitly for admin views. Member page titles resolve through a
    prefetch, so listing stays O(1) queries.
    """
    queryset = CategoryBinding.objects.filter(
        namespace=namespace,
        normalized_title=normalized_title,
        released_at__isnull=True,
    ).select_related("page")
    if not include_deleted_pages:
        queryset = queryset.filter(page__is_deleted=False, page__is_suppressed=False)
    if hide_suppressed_revisions:
        queryset = queryset.filter(
            Q(page__current_revision__isnull=True) | Q(page__current_revision__suppressed=False)
        )
    return (
        queryset.annotate(effective_sort_key=_effective_sort_key())
        .prefetch_related(active_primary_bindings_prefetch("page__title_bindings"))
        .order_by(Lower("effective_sort_key"), "page_id")
    )


def category_binding_history(
    normalized_title: str,
    *,
    namespace: int = CATEGORY,
    hide_suppressed_revisions: bool = True,
) -> QuerySet[CategoryBinding]:
    """Return all binding intervals for one category, newest first.

    Rows include released memberships; the active predicate is
    ``released_at IS NULL``. Pages with a suppressed current revision stay hidden
    unless the caller opts in.
    """
    queryset = CategoryBinding.objects.select_related("page").filter(
        namespace=namespace, normalized_title=normalized_title
    )
    if hide_suppressed_revisions:
        queryset = queryset.filter(
            Q(page__current_revision__isnull=True) | Q(page__current_revision__suppressed=False)
        )
    return queryset.prefetch_related(
        active_primary_bindings_prefetch("page__title_bindings")
    ).order_by("-created_at", "-id")
