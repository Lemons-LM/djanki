"""Remote parser adapter for the Rust parse-v1 service.

The service is the production target (ADR 0014, phase 1); this adapter keeps the
in-process ``WikitextParser`` boundary unchanged. Facts come from the service over
``POST /internal/v1/parse``; HTML rendering still uses the local render-v1
implementation until the Rust renderer lands.
"""

from __future__ import annotations

import json
from urllib import error, request

from apps.core.exceptions import ParserServiceError
from apps.core.services.parser import (
    PARSER_CONTRACT_NAME,
    PARSER_CONTRACT_VERSION,
    ParsedWikitext,
)
from apps.parser.render import render_wikitext_html


class RemoteWikitextParser:
    """A ``WikitextParser`` backed by the Rust service."""

    def __init__(self, base_url: str, *, token: str = "", timeout: float = 2.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def parse(self, wikitext: str) -> ParsedWikitext:
        """Fetch parse-v1 facts from the service.

        Raises:
            ParserServiceError: If the service is unreachable, returns a non-200
                status, or reports a different contract version.
        """
        body = json.dumps({"wikitext": wikitext}, ensure_ascii=False).encode("utf-8")
        http_request = request.Request(
            f"{self.base_url}/internal/v1/parse",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        if self.token:
            http_request.add_header("X-Djanki-Internal-Token", self.token)
        expected = f"{PARSER_CONTRACT_NAME}/{PARSER_CONTRACT_VERSION}"
        try:
            with request.urlopen(http_request, timeout=self.timeout) as response:
                contract = response.headers.get("X-Djanki-Contract")
                payload = response.read()
        except error.HTTPError as exc:
            raise ParserServiceError(f"Parser service returned HTTP {exc.code}") from exc
        except (error.URLError, TimeoutError) as exc:
            raise ParserServiceError(f"Parser service is unavailable: {exc}") from exc
        if contract != expected:
            raise ParserServiceError(
                f"Parser service contract {contract!r} does not match {expected!r}"
            )
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ParserServiceError("Parser service returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise ParserServiceError("Parser service returned a non-object response")
        return ParsedWikitext(
            redirect_target=_optional_string(data.get("redirect_target")),
            link_targets=_string_list(data.get("link_targets")),
            template_targets=_string_list(data.get("template_targets")),
            sections=_string_list(data.get("sections")),
            categories=_string_list(data.get("categories")),
            images=_string_list(data.get("images")),
        )

    def render_html(self, wikitext: str, *, link_prefix: str = "/wiki/") -> str:
        """Render locally through render-v1 until the Rust renderer exists."""
        return render_wikitext_html(wikitext, link_prefix=link_prefix)


def _optional_string(value: object) -> str | None:
    """Return ``value`` when it is a string or ``None``, else fail the contract."""
    if value is None or isinstance(value, str):
        return value
    raise ParserServiceError("Parser service returned a non-string redirect_target")


def _string_list(value: object) -> list[str]:
    """Return a list of strings, failing the contract on any other shape."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ParserServiceError("Parser service returned a non-string list")
    return value
