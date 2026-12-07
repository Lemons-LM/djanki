"""Primary-title changes notify registered handlers."""

import pytest

from apps.core import projections
from apps.core.services.content import copy_properties
from apps.core.services.pages import edit_page
from apps.core.services.revisions import get_revision_state
from tests.factories import make_page, make_user

pytestmark = pytest.mark.django_db


def test_title_handler_receives_primary_rename(monkeypatch):
    """A primary-title change calls every registered handler with both titles."""
    calls = []
    monkeypatch.setitem(
        projections._PAGE_TITLE_HANDLERS,
        "test",
        lambda *, page, old_title, new_title: calls.append((old_title, new_title)),
    )
    author = make_user(username="title-author", superuser=True)
    page = make_page(title="Old Name", author=author)
    assert page.current_revision is not None
    state = get_revision_state(page.current_revision)
    properties = copy_properties(state["properties"].as_json())
    properties["titles"]["primary"] = "New Name"

    assert page.current_revision_id is not None
    edit_page(
        page_id=page.pk,
        author=author,
        base_revid=page.current_revision_id,
        properties=properties,
    )

    assert calls == [("Old Name", "New Name")]


def test_title_handler_not_called_for_alias_only_change(monkeypatch):
    """Adding an alias leaves the primary title alone and notifies nobody."""
    calls = []
    monkeypatch.setitem(
        projections._PAGE_TITLE_HANDLERS,
        "test",
        lambda *, page, old_title, new_title: calls.append((old_title, new_title)),
    )
    author = make_user(username="alias-author", superuser=True)
    page = make_page(title="Stable Name", author=author)
    assert page.current_revision is not None
    state = get_revision_state(page.current_revision)
    properties = copy_properties(state["properties"].as_json())
    properties["titles"]["aliases"] = ["Alt Name"]

    assert page.current_revision_id is not None
    edit_page(
        page_id=page.pk,
        author=author,
        base_revid=page.current_revision_id,
        properties=properties,
    )

    assert calls == []
