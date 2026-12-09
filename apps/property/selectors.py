"""Read-only category binding queries for API, admin and future category pages."""

from __future__ import annotations

from collections.abc import Iterable

from django.db.models import OuterRef, Q, QuerySet, Subquery, Value
from django.db.models.functions import Coalesce, Lower, NullIf

from apps.core.constants import SlotRole
from apps.core.models.page import Page
from apps.core.models.slot import RevisionSlot
from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import CATEGORY
from apps.core.selectors import active_primary_bindings_prefetch
from apps.property.models.category import CategoryBinding

HIDDEN_CATEGORY_MAGIC_WORD = "__hiddencat__"
"""Lower-cased ``__HIDDENCAT__`` marker used to detect hidden categories."""


def hidden_category_keys(keys: Iterable[str], *, namespace: int = CATEGORY) -> set[str]:
    """Return the normalized category keys whose category page is hidden.

    A category is hidden when its current main slot contains the
    ``__HIDDENCAT__`` magic word. Missing or deleted category pages are not hidden.
    The lookup uses two queries regardless of the number of categories.
    """
    wanted = set(keys)
    if not wanted:
        return set()
    page_ids = dict(
        TitleBinding.objects.filter(
            namespace=namespace,
            normalized_title__in=wanted,
            is_primary=True,
            released_at__isnull=True,
            page__is_deleted=False,
        ).values_list("normalized_title", "page_id")
    )
    if not page_ids:
        return set()
    contents = RevisionSlot.objects.filter(
        revision_id__in=Page.objects.filter(pk__in=page_ids.values()).values(
            "current_revision_id"
        ),
        role=SlotRole.MAIN,
    ).values_list("revision__page_id", "content__data")
    hidden_pages = {
        page_id
        for page_id, text in contents
        if isinstance(text, str) and HIDDEN_CATEGORY_MAGIC_WORD in text.casefold()
    }
    return {key for key, page_id in page_ids.items() if page_id in hidden_pages}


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
