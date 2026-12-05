"""Tests for browser-facing wiki routes."""

import pytest
from django.test import Client

from apps.core.constants import SlotRole
from apps.core.services.moves import move_page
from apps.core.services.pages import create_page, edit_page
from apps.core.services.revisions import get_revision_state

pytestmark = pytest.mark.django_db


def test_page_view_renders_escaped_main_content(user):
    """Page content is rendered as escaped HTML."""
    create_page(
        title="Browser Page",
        main_content="<script>alert('unsafe')</script>",
        author=user,
    )
    client = Client()
    client.force_login(user)

    response = client.get("/wiki/Browser_Page")

    assert response.status_code == 200
    assert b"&lt;script&gt;" in response.content
    assert b"<script>" not in response.content


def test_page_view_renders_wikitext_markup(user):
    """Headings, links and emphasis are rendered instead of shown as source text."""
    create_page(
        title="Markup Page",
        main_content="== History ==\nSee [[Other Page|the other]] and '''bold'''.",
        author=user,
    )
    client = Client()
    client.force_login(user)

    response = client.get("/wiki/Markup_Page")

    assert response.status_code == 200
    assert b"<h2>History</h2>" in response.content
    assert b'<a href="/wiki/Other_Page">the other</a>' in response.content
    assert b"<strong>bold</strong>" in response.content
    assert b"[[Other Page|the other]]" not in response.content


def test_alias_and_redirect_titles_permanently_redirect(user):
    """Aliases and moved-page redirects point to the canonical page URL."""
    page = create_page(
        title="Browser Main",
        main_content="Content",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Browser Main", "aliases": ["Browser Alias"]},
        },
    ).value
    base_revid = page.current_revision_id
    assert base_revid is not None
    move_page(
        page_id=page.pk,
        new_title="Browser Target",
        author=user,
        base_revid=base_revid,
    )
    client = Client()
    client.force_login(user)

    alias_response = client.get("/wiki/Browser_Alias")
    moved_response = client.get("/wiki/Browser_Main")

    assert alias_response.status_code == 301
    assert moved_response.status_code == 301
    assert alias_response["Location"] == moved_response["Location"]
    assert "Browser%20Target" in moved_response["Location"]


def test_edit_view_creates_revision_and_redirects_to_page(user):
    """A permitted page edit uses the core service and redirects canonically."""
    page = create_page(title="Editable Page", main_content="Before", author=user).value
    client = Client()
    client.force_login(user)

    response = client.post(
        "/wiki/Editable_Page/edit",
        {
            "main": "After",
            "base_revid": page.current_revision_id,
            "comment": "Updated text",
        },
    )

    page.refresh_from_db()
    assert response.status_code == 302
    assert response["Location"] == "/wiki/Editable%20Page"
    current_revision = page.current_revision
    assert current_revision is not None
    assert get_revision_state(current_revision)[SlotRole.MAIN].text == "After"
    page_response = client.get("/wiki/Editable_Page")
    assert page_response.status_code == 200
    assert b'href="/wiki/Editable%20Page/edit"' in page_response.content


def test_edit_view_rejects_stale_revision_without_overwriting(user):
    """Stale browser submissions preserve the submitted draft and do not write."""
    page = create_page(title="Conflict Page", main_content="Original", author=user).value
    stale_revid = page.current_revision_id
    assert stale_revid is not None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=stale_revid,
        main="Newer saved text",
    )
    client = Client()
    client.force_login(user)

    response = client.post(
        "/wiki/Conflict_Page/edit",
        {"main": "My draft", "base_revid": stale_revid, "comment": ""},
    )

    page.refresh_from_db()
    assert response.status_code == 409
    assert b"My draft" in response.content
    current_revision = page.current_revision
    assert current_revision is not None
    assert get_revision_state(current_revision)[SlotRole.MAIN].text == "Newer saved text"


def test_edit_view_forbids_user_without_edit_permission(plain_user, user):
    """A signed-in reader without edit permission cannot access the edit form."""
    create_page(title="Restricted Edit", main_content="Text", author=user)
    client = Client()
    client.force_login(plain_user)

    response = client.get("/wiki/Restricted_Edit/edit")

    assert response.status_code == 403
