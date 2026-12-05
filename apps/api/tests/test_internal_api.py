"""Tests for the internal service-to-service parse endpoint."""

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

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
    }

    padded = _post(client, {"wikitext": "  #REDIRECT [[Foo]]  "})
    assert padded.status_code == 200
    assert padded.data["redirect_target"] == "Foo"


@override_settings(DJANKI_INTERNAL_TOKEN=TOKEN)
def test_internal_parse_rejects_a_missing_wikitext_field():
    """A malformed body returns a 400 validation envelope."""
    response = _post(APIClient(), {"text": "Hello"})

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "wikitext" in response.data["error"]["details"]
