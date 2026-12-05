"""Tests for unified operation history."""

import pytest
from django.utils.translation import gettext, override

from apps.core.services.pages import create_page
from apps.special.models import OperationLog
from apps.special.services.cells import page_cell, text_cell, title_cell
from apps.special.services.listings import (
    Column,
    Listing,
    Param,
    get_listing,
    listing_sections,
    resolve_params,
)
from tests.factories import make_page

pytestmark = pytest.mark.django_db


def test_page_mutations_are_recorded_and_queryable(api_client, user):
    """Page operation events are persisted and filtered through the read API."""
    page = create_page(
        title="Logged page",
        main_content="Initial text",
        author=user,
        comment="Create for audit",
    ).value

    entry = OperationLog.objects.get(event="page.created", target_id=page.pk)
    assert entry.actor_id == user.pk
    assert entry.target_title == "Logged page"
    assert entry.reason == "Create for audit"

    response = api_client.get(
        "/api/v1/operations/",
        {"target_type": "page", "target_id": page.pk},
    )

    assert response.status_code == 200
    assert response.data["results"][0]["event"] == "page.created"


def test_operation_filter_rejects_reversed_time_range(api_client):
    """A since filter later than until returns a client validation error."""
    response = api_client.get(
        "/api/v1/operations/",
        {"since": "2025-01-02T00:00:00Z", "until": "2025-01-01T00:00:00Z"},
    )

    assert response.status_code == 400


def test_simplified_chinese_catalog_translates_operation_labels():
    """The shipped Chinese catalog translates operation-history model labels."""
    with override("zh-hans"):
        assert gettext("Operation log") == "操作日志"


def _sample_listing() -> Listing:
    """Return a listing used only by the framework tests."""
    return Listing(
        slug="sample",
        title="Sample",
        description="Sample listing",
        section="pages",
        columns=(Column("title", "Title", "text"),),
        source=lambda request, params: [],
        row=lambda obj: [text_cell(str(obj))],
        params=(Param("prefix", "Prefix"),),
    )


def test_listing_registry_lookup_and_sections():
    """Lookups take an explicit registry, and sections keep their order."""
    listing = _sample_listing()
    registry = {"sample": listing}
    assert get_listing("sample", registry) is listing
    assert get_listing("missing", registry) is None
    assert [section for section, _ in listing_sections(registry)] == ["pages"]


def test_resolve_params_ignores_unknown_and_truncates():
    """Unknown params are dropped and long values are truncated."""
    listing = _sample_listing()
    params = resolve_params(listing, {"prefix": "A" * 500, "unknown": "x"})
    assert params["prefix"] == "A" * 255


def test_cells_render_page_and_title_links(user):
    """Page and title cells point at canonical wiki URLs."""
    page = make_page(title="Cell Page", author=user)
    cell = page_cell(page)
    assert cell["url"] == "/wiki/Cell_Page"
    assert title_cell(14, "Cat")["url"] == "/wiki/Category:Cat"
