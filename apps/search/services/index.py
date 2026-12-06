"""Search-document projection and query services."""

from __future__ import annotations

import json

from django.db import transaction
from django.db.models import Case, IntegerField, Q, QuerySet, Value, When
from django.utils import timezone

from apps.core.constants import SlotRole
from apps.core.exceptions import ContentValidationError, PermissionDenied
from apps.core.models.page import Page
from apps.core.models.revision import Revision
from apps.core.namespaces import MEDIAWIKI
from apps.core.permissions import can
from apps.core.services.revisions import get_revision_state
from apps.search.models import SearchDocument
from common.hooks import apply_filters


def _primary_title(properties: dict[str, object]) -> str:
    """Return the validated primary page title from revision properties."""
    titles = properties.get("titles")
    if not isinstance(titles, dict) or not isinstance(titles.get("primary"), str):
        raise ContentValidationError("Properties must contain a primary title")
    return titles["primary"]


def sync_search_document(
    *,
    page: Page,
    revision: Revision,
    properties: dict[str, object],
) -> None:
    """Update a page's searchable snapshot within the revision transaction."""
    if page.namespace == MEDIAWIKI or page.is_suppressed or revision.suppressed:
        # Interface messages are configuration, not content, and a suppressed
        # page or revision is invisible everywhere else. Remove any stale row too.
        SearchDocument.objects.filter(page=page).delete()
        return
    state = get_revision_state(revision)
    main_text = state[SlotRole.MAIN].text
    title = _primary_title(properties)
    properties_text = json.dumps(properties, ensure_ascii=False, sort_keys=True)
    SearchDocument.objects.update_or_create(
        page=page,
        defaults={
            "source_revision": revision,
            "title": title,
            "searchable_text": f"{title}\n{main_text}\n{properties_text}",
            "snippet_text": main_text,
            "updated_at": timezone.now(),
        },
    )


def search_documents(*, query: str, user: object) -> QuerySet[SearchDocument]:
    """Return visible indexed pages matching a case-insensitive substring query.

    Title matches rank before text and property matches; within a tier results are
    newest first. Ordering is not part of the search-v1 contract.
    """
    normalized_query = query.strip()
    if not normalized_query:
        return SearchDocument.objects.none()
    if not can(user, "read"):
        raise PermissionDenied("You may not search this wiki")
    normalized_query = str(apply_filters("search.query", normalized_query, user=user)).strip()
    if not normalized_query:
        return SearchDocument.objects.none()
    return (
        SearchDocument.objects.select_related("page", "source_revision")
        .exclude(page__namespace=MEDIAWIKI)
        .filter(page__is_deleted=False, page__is_suppressed=False)
        .filter(page__current_revision__suppressed=False)
        .filter(
            Q(title__icontains=normalized_query) | Q(searchable_text__icontains=normalized_query)
        )
        .order_by(
            Case(
                When(title__icontains=normalized_query, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            ),
            "-updated_at",
            "page_id",
        )
    )


def search_snippet(document: SearchDocument, query: str, *, radius: int = 70) -> str:
    """Return a plain-text excerpt around the first query match."""
    text = document.snippet_text or document.title
    match_at = text.casefold().find(query.casefold())
    if match_at < 0:
        text = (
            document.title
            if query.casefold() in document.title.casefold()
            else document.searchable_text
        )
        match_at = text.casefold().find(query.casefold())
    if match_at < 0:
        return text[: radius * 2]
    start = max(match_at - radius, 0)
    end = min(match_at + len(query) + radius, len(text))
    prefix = "…" if start else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{text[start:end]}{suffix}"


def rebuild_search_index(*, check_only: bool = False) -> int:
    """Rebuild the search projection or report exact current-state drift."""
    from apps.core.models.page import Page

    pages = (
        Page.objects.exclude(current_revision__isnull=True)
        .exclude(namespace=MEDIAWIKI)
        .filter(is_suppressed=False, current_revision__suppressed=False)
        .select_related("current_revision")
        .order_by("pk")
    )
    old_count = SearchDocument.objects.count()
    if check_only:
        expected = set()
        for page in pages.iterator():
            revision = page.current_revision
            if revision is None:
                continue
            state = get_revision_state(revision)
            properties = state[SlotRole.PROPERTIES].as_json()
            main_text = state[SlotRole.MAIN].text
            title = _primary_title(properties)
            searchable_text = f"{title}\n{main_text}\n{json.dumps(properties, ensure_ascii=False, sort_keys=True)}"
            expected.add((page.pk, revision.pk, title, searchable_text, main_text))
        actual = set(
            SearchDocument.objects.values_list(
                "page_id",
                "source_revision_id",
                "title",
                "searchable_text",
                "snippet_text",
            )
        )
        return len(expected.symmetric_difference(actual))

    with transaction.atomic():
        SearchDocument.objects.all().delete()
        for page in pages.iterator():
            revision = page.current_revision
            if revision is None:
                continue
            properties = get_revision_state(revision)[SlotRole.PROPERTIES].as_json()
            sync_search_document(page=page, revision=revision, properties=properties)
    return old_count
