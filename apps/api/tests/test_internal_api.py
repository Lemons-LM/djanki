"""Tests for the internal service-to-service parse endpoint."""

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.models.site import SiteConfig
from tests.factories import make_page

pytestmark = pytest.mark.django_db

TOKEN = "internal-test-token"


def _post(client: APIClient, payload: dict, token: str | None = TOKEN):
    """POST to the internal parse endpoint with an optional token header."""
    return client.post(
        "/internal/v1/parse",
        payload,
        format="json",
        HTTP_X_DJANKI_INTERNAL_TOKEN=token or "",
    )


def _post_markdown(client: APIClient, payload: dict, token: str | None = TOKEN):
    """POST to the internal Markdown fact endpoint with an optional token header."""
    return client.post(
        "/internal/v1/parse-markdown",
        payload,
        format="json",
        HTTP_X_DJANKI_INTERNAL_TOKEN=token or "",
    )


def _get(client: APIClient, params: dict, token: str | None = TOKEN):
    """GET the internal search endpoint with an optional token header."""
    return client.get(
        "/internal/v1/search",
        params,
        HTTP_X_DJANKI_INTERNAL_TOKEN=token or "",
    )


@override_settings(DJANKI_INTERNAL_TOKEN="")
def test_internal_routes_are_absent_when_no_token_is_configured():
    """An unset token disables the endpoint entirely."""
    response = _post(APIClient(), {"wikitext": "Hello"})

    assert response.status_code == 404


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_requires_the_shared_token():
    """Missing and wrong tokens fail with the standard error envelope."""
    client = APIClient()

    missing = _post(client, {"wikitext": "Hello"}, token=None)
    assert missing.status_code == 403
    assert missing.data["error"]["code"] == "permission_denied"

    wrong = _post(client, {"wikitext": "Hello"}, token="not-the-token")
    assert wrong.status_code == 403
    assert wrong.data["error"]["code"] == "permission_denied"


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_returns_contract_v1_facts():
    """A valid call returns the parse-v1 shape and contract header."""
    response = _post(
        APIClient(),
        {"wikitext": "#REDIRECT [[Foo]] to {{Bar}} and [[Baz|caption]]"},
    )

    assert response.status_code == 200
    assert response["X-Djanki-Contract"] == "wikitext-parser/1"
    assert response.data == {
        "redirect_target": "Foo",
        "link_targets": ["Foo", "Baz"],
        "template_targets": ["Bar"],
        "sections": [],
        "categories": [],
        "images": [],
        "external_links": [],
    }


@override_settings(DJANKI_INTERNAL_TOKEN="")
def test_internal_parse_markdown_is_absent_when_no_token_is_configured():
    """An unset token disables the Markdown fact endpoint too."""
    response = _post_markdown(APIClient(), {"markdown": "Hello"})

    assert response.status_code == 404


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_markdown_returns_contract_v1_facts():
    """A valid call returns the Markdown fact shape and contract header."""
    response = _post_markdown(
        APIClient(),
        {"markdown": "[[Foo]] {{Bar}} [x](https://e.com)"},
    )

    assert response.status_code == 200
    assert response["X-Djanki-Contract"] == "markdown-parser/1"
    assert response.data == {
        "link_targets": ["Foo"],
        "template_targets": ["Bar"],
        "external_links": ["https://e.com"],
        "images": [],
    }


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_accepts_blank_and_preserves_whitespace():
    """An empty document is valid, and surrounding whitespace is not trimmed."""
    client = APIClient()

    empty = _post(client, {"wikitext": ""})
    assert empty.status_code == 200
    assert empty.data == {
        "redirect_target": None,
        "link_targets": [],
        "template_targets": [],
        "sections": [],
        "categories": [],
        "images": [],
        "external_links": [],
    }

    padded = _post(client, {"wikitext": "  #REDIRECT [[Foo]]  "})
    assert padded.status_code == 200
    assert padded.data["redirect_target"] == "Foo"


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_rejects_oversized_documents():
    """The internal parse endpoint bounds the document size."""
    response = _post(APIClient(), {"wikitext": "x" * 1_000_001})

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "wikitext" in response.data["error"]["details"]


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_rejects_a_missing_wikitext_field():
    """A malformed body returns a 400 validation envelope."""
    response = _post(APIClient(), {"text": "Hello"})

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "wikitext" in response.data["error"]["details"]


@override_settings(DJANKI_INTERNAL_TOKEN="")
def test_internal_search_is_absent_when_no_token_is_configured():
    """An unset token disables the search endpoint too."""
    response = _get(APIClient(), {"q": "anything"})

    assert response.status_code == 404


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_search_returns_contract_v1_hits(user):
    """Search returns the search-v1 shape and contract header."""
    make_page(title="Coast", main="A lighthouse stands by the coast.", author=user)

    response = _get(APIClient(), {"q": "lighthouse"})

    assert response.status_code == 200
    assert response["X-Djanki-Contract"] == "search/1"
    hit = response.data["results"][0]
    assert hit["title"] == "Coast"
    assert hit["page_id"] > 0
    assert hit["revision_id"] > 0
    assert "lighthouse" in hit["snippet"]


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_search_can_run_as_a_named_user(user):
    """The optional user parameter selects the actor whose read right is checked."""
    make_page(title="Coast", main="A lighthouse stands by the coast.", author=user)

    response = _get(APIClient(), {"q": "lighthouse", "user": user.username})

    assert response.status_code == 200
    assert response.data["results"][0]["title"] == "Coast"


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_search_rejects_an_unknown_user():
    """An unknown actor is a validation error, not a silent anonymous fallback."""
    response = _get(APIClient(), {"q": "lighthouse", "user": "nobody"})

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "user" in response.data["error"]["details"]


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_search_enforces_read_permission(user):
    """Anonymous internal search still follows the site's read policy."""
    config = SiteConfig.get_solo()
    config.anonymous_read = False
    config.save(update_fields=["anonymous_read"])
    make_page(title="Coast", main="A lighthouse stands by the coast.", author=user)

    response = _get(APIClient(), {"q": "lighthouse"})

    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_search_honours_limit_and_offset(user):
    """limit and offset are applied to the ordered result set."""
    make_page(title="Coast", main="Shared word: lighthouse.", author=user)
    make_page(title="Mountain", main="Shared word: lighthouse.", author=user)

    first = _get(APIClient(), {"q": "lighthouse", "limit": 1})
    second = _get(APIClient(), {"q": "lighthouse", "limit": 1, "offset": 1})

    assert len(first.data["results"]) == 1
    assert len(second.data["results"]) == 1
    assert first.data["results"][0]["page_id"] != second.data["results"][0]["page_id"]
