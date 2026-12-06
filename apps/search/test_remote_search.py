"""Tests for the Rust search client, indexing sink and internal proxy."""

import json
import threading
from typing import Any
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.models.site import SiteConfig
from apps.core.namespaces import MEDIAWIKI
from apps.core.services.pages import create_page, suppress_revision
from apps.search.services.remote import (
    RemoteSearchClient,
    document_payload,
    push_event,
    rebuild_remote_search_index,
)
from tests.factories import make_page

pytestmark = pytest.mark.django_db

TOKEN = "search-test-token"


@pytest.fixture
def search_service():
    """Run a stub search-v1 service and expose its URL/state."""
    state: dict[str, Any] = {"requests": []}

    class Handler(BaseHTTPRequestHandler):
        def _read_body(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            return json.loads(raw) if raw else {}

        def _respond(self, payload, contract=None, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            if contract:
                self.send_header("X-Djanki-Contract", contract)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):  # noqa: N802 - http.server API
            body = self._read_body()
            state["requests"].append(("POST", self.path, body))
            state["token"] = self.headers.get("X-Djanki-Internal-Token")
            if self.path.endswith("/reset"):
                self._respond({"ok": True})
            else:
                self._respond({"ok": True, "page_id": body.get("page_id") or 1})

        def do_DELETE(self):  # noqa: N802 - http.server API
            state["requests"].append(("DELETE", self.path, None))
            self._respond({"ok": True})

        def do_GET(self):  # noqa: N802 - http.server API
            state["requests"].append(("GET", self.path, None))
            self._respond(
                {
                    "results": [
                        {
                            "page_id": state.get("hit_page_id", 1),
                            "revision_id": 10,
                            "title": state.get("hit_title", "Remote Page"),
                            "snippet": "…lighthouse…",
                        }
                    ]
                },
                contract="search/1",
            )

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()


def test_client_round_trips_index_and_search(search_service):
    """The client sends the token and validates the search contract."""
    url, state = search_service
    client = RemoteSearchClient(url, token=TOKEN)

    page_id = client.index_document(
        {"page_id": 7, "revision_id": 70, "title": "T", "text": "body", "properties": "{}"}
    )
    client.remove(7)
    client.reset()
    results = client.search("lighthouse", limit=5, offset=0)

    assert page_id == 7
    assert state["token"] == TOKEN
    assert results[0]["title"] == "Remote Page"
    assert [request[0] for request in state["requests"]] == ["POST", "DELETE", "POST", "GET"]


def test_document_payload_skips_hidden_pages(user):
    """Deleted pages and suppressed current revisions have no document."""
    page = create_page(title="Remote Payload", main_content="Body", author=user).value
    payload = document_payload(page)
    assert payload is not None
    assert payload["title"] == "Remote Payload"
    assert payload["text"] == "Body"
    assert payload["page_id"] == page.pk

    revision_id = page.current_revision_id
    assert revision_id is not None
    suppress_revision(revision_id=revision_id, author=user, suppressed=True)
    page.refresh_from_db()
    assert document_payload(page) is None

    page.is_suppressed = True
    page.save(update_fields=["is_suppressed"])
    assert document_payload(page) is None

    interface = create_page(
        title="Common.css",
        namespace=MEDIAWIKI,
        main_content="body{}",
        author=user,
    ).value
    assert document_payload(interface) is None


def test_push_event_indexes_and_removes(search_service, user):
    """The outbox sink upserts revisions and removes deleted pages."""
    url, state = search_service
    page = create_page(title="Sink Page", main_content="Body", author=user).value

    with override_settings(DJANKI_SEARCH_SERVICE_URL=url, DJANKI_INTERNAL_TOKEN=TOKEN):
        push_event(
            {
                "type": "revision.created",
                "data": {"page_id": page.pk, "revision_id": page.current_revision_id},
            }
        )
        push_event({"type": "page.deleted", "data": {"page_id": page.pk}})

    assert [request[0] for request in state["requests"]] == ["POST", "DELETE"]


def test_rebuild_resets_and_pushes_visible_pages(search_service, user):
    """A rebuild clears the index and pushes every visible page."""
    url, state = search_service
    make_page(title="Rebuild One", main="Body", author=user)
    make_page(title="Rebuild Two", main="Body", author=user)

    with override_settings(DJANKI_SEARCH_SERVICE_URL=url, DJANKI_INTERNAL_TOKEN=TOKEN):
        pushed = rebuild_remote_search_index()

    methods = [request[0] for request in state["requests"]]
    assert pushed == 2
    assert methods.count("POST") == 3  # one reset + two documents


def test_internal_search_proxies_to_the_service(search_service, user):
    """The internal endpoint returns Rust results when a URL and sink are configured."""
    url, state = search_service
    page = make_page(title="Remote Hit", main="Body", author=user)
    state["hit_page_id"] = page.pk
    state["hit_title"] = "Remote Hit"

    with override_settings(
        DJANKI_SEARCH_SERVICE_URL=url,
        DJANKI_INTERNAL_TOKEN=TOKEN,
        DJANKI_OUTBOX_SINK="apps.search.services.remote.push_event",
    ):
        response = APIClient().get(
            "/internal/v1/search",
            {"q": "lighthouse"},
            HTTP_X_DJANKI_INTERNAL_TOKEN=TOKEN,
        )

    assert response.status_code == 200
    assert response["X-Djanki-Contract"] == "search/1"
    assert response.data["results"][0]["title"] == "Remote Hit"


def test_internal_search_drops_hits_hidden_in_the_database(search_service, user):
    """A stale index cannot return a deleted page through the proxy."""
    url, state = search_service
    page = make_page(title="Hidden Remote Hit", main="Body", author=user)
    state["hit_page_id"] = page.pk
    page.is_deleted = True
    page.save(update_fields=["is_deleted"])

    with override_settings(
        DJANKI_SEARCH_SERVICE_URL=url,
        DJANKI_INTERNAL_TOKEN=TOKEN,
        DJANKI_OUTBOX_SINK="apps.search.services.remote.push_event",
    ):
        response = APIClient().get(
            "/internal/v1/search",
            {"q": "lighthouse"},
            HTTP_X_DJANKI_INTERNAL_TOKEN=TOKEN,
        )

    assert response.status_code == 200
    assert response.data["results"] == []


def test_internal_search_uses_database_without_the_remote_sink(search_service, user):
    """An unmaintained remote index is not trusted as the query authority."""
    url, state = search_service

    with override_settings(
        DJANKI_SEARCH_SERVICE_URL=url,
        DJANKI_INTERNAL_TOKEN=TOKEN,
        DJANKI_OUTBOX_SINK="apps.core.services.outbox.log_sink",
    ):
        response = APIClient().get(
            "/internal/v1/search",
            {"q": "lighthouse"},
            HTTP_X_DJANKI_INTERNAL_TOKEN=TOKEN,
        )

    assert response.status_code == 200
    assert response.data["results"] == []
    assert not any(request[0] == "GET" for request in state["requests"])


def test_internal_search_proxy_still_enforces_read(search_service, user):
    """The proxy path keeps the caller's read check before querying."""
    url, _ = search_service
    make_page(title="Private Remote", main="Secret", author=user)
    config = SiteConfig.get_solo()
    config.anonymous_read = False
    config.save(update_fields=["anonymous_read"])

    with override_settings(
        DJANKI_SEARCH_SERVICE_URL=url,
        DJANKI_INTERNAL_TOKEN=TOKEN,
        DJANKI_OUTBOX_SINK="apps.search.services.remote.push_event",
    ):
        response = APIClient().get(
            "/internal/v1/search",
            {"q": "secret"},
            HTTP_X_DJANKI_INTERNAL_TOKEN=TOKEN,
        )

    assert response.status_code == 403
