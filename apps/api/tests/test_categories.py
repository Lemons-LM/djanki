"""Tests for the category member endpoints."""

import pytest

pytestmark = pytest.mark.django_db


def _create_page_with_category(api_client, title: str, category: str) -> int:
    """Create one page carrying a category and return its id."""
    created = api_client.post(
        "/api/v1/pages/",
        {
            "title": title,
            "main": "Hello",
            "properties": {
                "schema": 1,
                "titles": {"primary": title, "aliases": []},
                "categories": [category],
            },
        },
        format="json",
    )
    assert created.status_code == 201
    return created.data["id"]


def test_category_members_listing(api_client):
    """Active members are listed with their page and binding metadata."""
    first = _create_page_with_category(api_client, "Member One", "People")
    second = _create_page_with_category(api_client, "Member Two", "People")

    response = api_client.get("/api/v1/categories/members/?title=People")
    assert response.status_code == 200
    page_ids = {row["page_id"] for row in response.data["results"]}
    assert page_ids == {first, second}
    row = response.data["results"][0]
    assert row["title"] == "People"
    assert row["page_title"] in {"Member One", "Member Two"}


def test_category_members_hide_deleted_pages(api_client):
    """Deleting a member page removes it from the default listing."""
    page_id = _create_page_with_category(api_client, "Doomed Member", "Vanished")
    revid = api_client.get(f"/api/v1/pages/{page_id}/").data["current_revision"]["revid"]
    deleted = api_client.delete(
        f"/api/v1/pages/{page_id}/",
        {"base_revid": revid},
        format="json",
    )
    assert deleted.status_code == 204

    response = api_client.get("/api/v1/categories/members/?title=Vanished")
    assert response.data["results"] == []


def test_category_bindings_history(api_client):
    """Released memberships remain queryable in the history endpoint."""
    page_id = _create_page_with_category(api_client, "History Member", "Tracked")
    revid = api_client.get(f"/api/v1/pages/{page_id}/").data["current_revision"]["revid"]
    api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {
            "base_revid": revid,
            "properties": {
                "schema": 1,
                "titles": {"primary": "History Member", "aliases": []},
                "categories": [],
            },
        },
        format="json",
    )

    response = api_client.get("/api/v1/categories/bindings/?title=Tracked")
    assert response.status_code == 200
    rows = response.data["results"]
    # The membership was released in place: one historical row, no longer active.
    assert len(rows) == 1
    assert rows[0]["is_active"] is False
    assert rows[0]["released_at"] is not None
