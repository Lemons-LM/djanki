"""Tests for keeping Page.redirect_target in sync with properties.redirect."""

import pytest

from apps.core.services.content import default_properties
from apps.core.services.pages import edit_page
from tests.factories import make_page

pytestmark = pytest.mark.django_db


def _base(page) -> int:
    """Return the page's current revision id, asserting it exists."""
    assert page.current_revision_id is not None
    return page.current_revision_id


def test_edit_page_adds_retargets_and_removes_redirect(user):
    """Editing the redirect property keeps the page pointer current."""
    target = make_page(title="Dest", author=user)
    other = make_page(title="Other", author=user)
    page = make_page(title="Src", author=user)

    properties = default_properties("Src")
    properties["redirect"] = {"target_page_id": target.pk}
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=_base(page),
        properties=properties,
    )
    page.refresh_from_db()
    assert page.redirect_target_id == target.pk

    properties["redirect"] = {"target_page_id": other.pk}
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=_base(page),
        properties=properties,
    )
    page.refresh_from_db()
    assert page.redirect_target_id == other.pk

    properties["redirect"] = None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=_base(page),
        properties=properties,
    )
    page.refresh_from_db()
    assert page.redirect_target_id is None


def test_editing_without_properties_keeps_the_redirect(user):
    """A text-only edit does not clear the redirect pointer."""
    target = make_page(title="Kept Dest", author=user)
    page = make_page(title="Kept Src", author=user)
    properties = default_properties("Kept Src")
    properties["redirect"] = {"target_page_id": target.pk}
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=_base(page),
        properties=properties,
    )
    page.refresh_from_db()
    assert page.current_revision_id is not None

    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=_base(page),
        main="New text",
    )
    page.refresh_from_db()
    assert page.redirect_target_id == target.pk
