"""Tests for browser-facing wiki routes."""

import pytest
from django.test import Client

from apps.core.services.moves import move_page
from apps.core.services.pages import create_page

pytestmark = pytest.mark.django_db


def test_page_view_renders_escaped_main_content(user):
    """Page content is rendered as escaped plain text."""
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
    moved = move_page(
        page_id=page.pk,
        new_title="Browser Target",
        author=user,
        base_revid=page.current_revision_id,
    ).value
    client = Client()
    client.force_login(user)

    alias_response = client.get("/wiki/Browser_Alias")
    moved_response = client.get("/wiki/Browser_Main")

    assert alias_response.status_code == 301
    assert moved_response.status_code == 301
    assert alias_response["Location"] == moved_response["Location"]
    assert "Browser%20Target" in moved_response["Location"]
