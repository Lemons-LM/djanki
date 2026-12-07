"""Lookup helpers for file description pages."""

from __future__ import annotations

from apps.core.exceptions import InvalidTitle
from apps.core.models.page import Page
from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import FILE
from apps.core.titles import normalize_title


def description_page(title: str) -> Page | None:
    """Return the file's description page, or ``None`` when it has none.

    A description page is a non-deleted, non-redirect ``core.Page`` holding the
    active primary title binding for the file title. Redirects and aliases at the
    title are deliberately not treated as description pages.
    """
    try:
        normalized = normalize_title(title, FILE)
    except InvalidTitle:
        return None
    if normalized.namespace != FILE:
        return None
    binding = (
        TitleBinding.objects.select_related("page")
        .filter(
            namespace=FILE,
            normalized_title=normalized.key,
            is_primary=True,
            released_at__isnull=True,
        )
        .first()
    )
    if binding is None:
        return None
    page = binding.page
    if page.is_deleted or page.redirect_target_id is not None:
        return None
    return page
