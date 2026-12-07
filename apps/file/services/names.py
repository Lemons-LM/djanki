"""Resolve file names through aliases and redirects to their primary File."""

from __future__ import annotations

from apps.core.exceptions import InvalidTitle
from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import FILE
from apps.core.titles import normalize_title
from apps.file.models import File


def resolve_file_names(names: list[str]) -> dict[str, File]:
    """Map each input file name's normalized key to its primary ``File``.

    Active namespace-6 title bindings are followed through alias and redirect
    pages to the page's primary title; legacy files without a description page
    fall back to an exact title match. Names that resolve to nothing are omitted.
    """
    keys: dict[str, str] = {}
    for raw in names:
        try:
            normalized = normalize_title(raw, FILE)
        except InvalidTitle:
            continue
        if normalized.namespace == FILE:
            keys[normalized.key] = normalized.display
    if not keys:
        return {}

    bindings = TitleBinding.objects.select_related(
        "page", "page__redirect_target"
    ).filter(
        namespace=FILE,
        normalized_title__in=list(keys),
        released_at__isnull=True,
    )
    page_by_key = {binding.normalized_title: binding.page for binding in bindings}

    final_pages: dict[str, object] = {}
    for key, page in page_by_key.items():
        seen: set[int] = set()
        current = page
        while (
            current.redirect_target_id is not None
            and current.pk not in seen
            and len(seen) < 5
        ):
            seen.add(current.pk)
            target = current.redirect_target
            if target is None:
                break
            current = target
        final_pages[key] = current

    page_ids = {page.pk for page in final_pages.values()}
    primary_by_page = {
        binding.page_id: binding.display_title
        for binding in TitleBinding.objects.filter(
            page_id__in=page_ids,
            is_primary=True,
            released_at__isnull=True,
        )
    }
    titles = {
        primary_by_page[page.pk]
        for page in final_pages.values()
        if page.pk in primary_by_page
    }
    files_by_title = {
        file.title: file
        for file in File.objects.filter(
            namespace=FILE,
            title__in=list(titles),
            is_deleted=False,
        )
    }

    resolved: dict[str, File] = {}
    for key, page in final_pages.items():
        title = primary_by_page.get(page.pk)
        if title is not None and title in files_by_title:
            resolved[key] = files_by_title[title]

    for key, display in keys.items():
        if key in page_by_key or key in resolved:
            continue
        file_record = File.objects.filter(
            namespace=FILE,
            title=display,
            is_deleted=False,
        ).first()
        if file_record is not None:
            resolved[key] = file_record

    return resolved
