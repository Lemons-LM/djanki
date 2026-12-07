"""Lookup helpers for file description pages."""

from __future__ import annotations

from apps.core.exceptions import InvalidTitle
from apps.core.models.page import Page
from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import FILE
from apps.core.services.content import copy_properties
from apps.core.services.revisions import get_revision_state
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


def file_description_properties(file) -> dict[str, str]:
    """Return a file's ``properties.file`` object, or an empty dict."""
    page = description_page(file.title)
    if page is None or page.current_revision_id is None:
        return {}
    properties = get_revision_state(page.current_revision)["properties"].as_json()
    raw = properties.get("file")
    return raw if isinstance(raw, dict) else {}


def file_description_categories(file) -> list[str]:
    """Return a file's description-page categories, or an empty list."""
    page = description_page(file.title)
    if page is None or page.current_revision_id is None:
        return []
    properties = get_revision_state(page.current_revision)["properties"].as_json()
    raw = properties.get("categories")
    return raw if isinstance(raw, list) else []


def build_file_properties(
    properties: dict,
    *,
    description: str,
    license: str,
    author: str,
    source: str,
) -> dict:
    """Return a copy of ``properties`` with the file metadata object set."""
    updated = copy_properties(properties)
    updated["file"] = {
        "description": description,
        "license": license,
        "author": author,
        "source": source,
    }
    return updated
