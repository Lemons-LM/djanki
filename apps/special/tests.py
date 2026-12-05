"""Tests for unified operation history."""

import pytest
from django.test import Client
from django.utils.translation import gettext, override

from apps.core.services.content import default_properties
from apps.core.services.pages import create_page, delete_page, edit_page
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
from apps.user.services.blocks import block_user
from tests.factories import make_page, make_user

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


def _base(page) -> int:
    """Return the page's current revision id, asserting it exists."""
    assert page.current_revision_id is not None
    return page.current_revision_id


def _redirect(page, target, user):
    """Turn ``page`` into a redirect to ``target``."""
    properties = default_properties(page.primary_title or "")
    properties["redirect"] = {"target_page_id": target.pk}
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=_base(page),
        properties=properties,
    )
    page.refresh_from_db()


def test_broken_redirects_lists_only_broken_targets(user):
    """Redirects to deleted targets are listed; live targets are not."""
    target = make_page(title="Broken Target", author=user)
    other = make_page(title="Live Target", author=user)
    good = make_page(title="Good Redirect", author=user)
    _redirect(good, other, user)
    bad = make_page(title="Bad Redirect", author=user)
    _redirect(bad, target, user)
    delete_page(page_id=target.pk, author=user, base_revid=_base(target))

    client = Client()
    client.force_login(user)
    body = client.get("/special/broken-redirects/").content.decode()

    assert "Bad Redirect" in body
    assert "Good Redirect" not in body


def test_lonely_pages_excludes_linked_targets(user):
    """A page with an inbound link is not lonely."""
    make_page(title="Linked Page", author=user)
    make_page(title="Lonely Page", author=user)
    make_page(title="Linking Page", main="[[Linked Page]]", author=user)

    client = Client()
    client.force_login(user)
    body = client.get("/special/lonely-pages/").content.decode()

    assert "Lonely Page" in body
    assert "Linked Page" not in body


def test_blocks_list_shows_active_only(user):
    """Active blocks are listed with their target name."""
    blocked = make_user(username="banned-user")
    block_user(target=blocked, blocked_by=user)

    client = Client()
    client.force_login(user)
    body = client.get("/special/blocks/").content.decode()

    assert "banned-user" in body


def test_action_requires_import_permission(plain_user):
    """Only callers with core.import_data may run maintenance."""
    client = Client()
    client.force_login(plain_user)

    assert client.post("/special/maintenance/rebuild-link-bindings/").status_code == 403


def test_action_rejects_get(user):
    """Maintenance actions are POST-only."""
    client = Client()
    client.force_login(user)

    assert client.get("/special/maintenance/rebuild-link-bindings/").status_code == 405


def test_action_runs_and_audits_once(user):
    """A run executes the service and records one audit row."""
    client = Client()
    client.force_login(user)

    response = client.post("/special/maintenance/rebuild-link-bindings/", {"mode": "run"})

    assert response.status_code == 200
    assert OperationLog.objects.filter(event="maintenance.link_bindings").count() == 1


def test_gc_run_requires_confirmation(user):
    """GC refuses to run without an explicit confirmation."""
    client = Client()
    client.force_login(user)

    response = client.post("/special/maintenance/gc-content/", {"mode": "run"})

    assert response.status_code == 400
    assert "confirm" in response.content.decode()
