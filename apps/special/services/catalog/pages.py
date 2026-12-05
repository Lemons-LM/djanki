"""Page-related special-page listings."""

from __future__ import annotations

from apps.core.models.page import Page
from apps.core.selectors import active_primary_bindings_prefetch
from apps.special.services.cells import datetime_cell, page_cell
from apps.special.services.listings import Column, Listing

NEW_PAGES = Listing(
    slug="new-pages",
    title="New pages",
    description="Newest live pages, most recent first.",
    section="pages",
    columns=(
        Column("title", "Title", "page"),
        Column("created", "Created", "datetime"),
    ),
    source=lambda request, params: (
        Page.objects.filter(is_deleted=False)
        .select_related("current_revision")
        .prefetch_related(active_primary_bindings_prefetch())
        .order_by("-created_at", "-pk")
    ),
    row=lambda page: [page_cell(page), datetime_cell(page.created_at)],
)

CATALOG: dict[str, Listing] = {NEW_PAGES.slug: NEW_PAGES}
"""Listings owned by this module, keyed by route slug."""
