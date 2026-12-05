"""Backend adapters for the versioned search contract.

:class:`DatabaseSearchBackend` is the first implementation: it indexes through the
existing ``SearchDocument`` projection and queries with database ``icontains``.
The contract it satisfies is ``docs/contracts/search-v1.md``.
"""

from __future__ import annotations

from apps.core.models.title_binding import TitleBinding
from apps.core.services.content import copy_properties, default_properties
from apps.core.services.pages import create_page, edit_page
from apps.core.services.titles import normalize_title
from apps.search.conformance import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    IndexDocument,
    SearchHit,
)
from apps.search.models import SearchDocument
from apps.search.services.index import search_documents, search_snippet
from apps.user.models import WikiUser


class DatabaseSearchBackend:
    """Search backend backed by the Django database projection.

    ``author`` owns pages created by :meth:`index`; conformance runs use a
    privileged user because the backend itself does not enforce read rights.
    """

    def __init__(self, author: WikiUser) -> None:
        self.author = author
        self._page_ids: list[int] = []

    def reset(self) -> None:
        """Delete the documents indexed by this instance.

        Pages and revisions are append-only and protected from hard deletion, so
        the adapter removes projection rows only; re-indexing upserts by title.
        """
        if self._page_ids:
            SearchDocument.objects.filter(page_id__in=self._page_ids).delete()
            self._page_ids = []

    def index(self, document: IndexDocument) -> int:
        """Create or update the page for ``document`` and index its current revision."""
        properties = copy_properties(default_properties(document.title))
        properties.update(document.properties)
        requested = normalize_title(document.title)
        binding = (
            TitleBinding.objects.select_related("page")
            .filter(
                namespace=requested.namespace,
                normalized_title=requested.key,
                released_at__isnull=True,
            )
            .first()
        )
        if binding is not None:
            page = binding.page
            assert page.current_revision_id is not None
            edit_page(
                page_id=page.pk,
                author=self.author,
                base_revid=page.current_revision_id,
                main=document.text,
                properties=properties,
            )
        else:
            page = create_page(
                title=document.title,
                main_content=document.text,
                author=self.author,
                properties=properties,
            ).value
        if page.pk not in self._page_ids:
            self._page_ids.append(page.pk)
        return page.pk

    def search(self, query: str, *, limit: int = DEFAULT_LIMIT, offset: int = 0) -> list[SearchHit]:
        """Return visible documents matching ``query`` in update order."""
        clamped = max(0, min(limit, MAX_LIMIT))
        if clamped == 0:
            return []
        documents = list(search_documents(query=query, user=self.author)[offset : offset + clamped])
        return [
            SearchHit(
                page_id=document.page_id,
                revision_id=document.source_revision_id,
                title=document.title,
                snippet=search_snippet(document, query),
            )
            for document in documents
        ]
