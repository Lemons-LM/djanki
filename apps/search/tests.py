"""Tests for the current-revision search projection."""

import pytest

from apps.core.exceptions import PermissionDenied
from apps.core.services.pages import create_page, edit_page
from apps.search.models import SearchDocument
from apps.search.services.index import rebuild_search_index, search_documents

pytestmark = pytest.mark.django_db


def test_search_projection_updates_with_revisions_and_rebuilds(user):
    """Search results follow new content and the rebuild check finds no drift."""
    page = create_page(
        title="Search target",
        main_content="A lighthouse stands by the coast",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Search target", "aliases": []},
            "categories": [],
            "infobox": {"location": "Coast"},
        },
    ).value

    document = SearchDocument.objects.get(page=page)
    assert document.source_revision_id == page.current_revision_id
    assert search_documents(query="lighthouse", user=user).get().page_id == page.pk

    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=page.current_revision_id,
        main="A mountain rises inland",
    )

    assert not search_documents(query="lighthouse", user=user).exists()
    assert search_documents(query="mountain", user=user).get().page_id == page.pk
    assert rebuild_search_index(check_only=True) == 0


def test_search_api_returns_page_hits(api_client, user):
    """Search API includes page, revision and snippet metadata."""
    create_page(
        title="API search",
        main_content="The searchable phrase lives here",
        author=user,
    )

    response = api_client.get("/api/v1/search/", {"q": "searchable phrase"})

    assert response.status_code == 200
    assert response.data["results"][0]["title"] == "API search"
    assert "searchable phrase" in response.data["results"][0]["snippet"]


def test_search_requires_read_permission(plain_user):
    """Search does not expose indexed content without the site's read right."""
    with pytest.raises(PermissionDenied):
        search_documents(query="anything", user=plain_user)
