"""Machine-readable page metadata for search engines and link previews.

Every value here is derived from data the page already renders, so the head and
the body cannot drift apart.
"""

from __future__ import annotations

import json
import re
from typing import Any

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

DESCRIPTION_LIMIT = 160
"""Characters a search result typically shows before truncating."""


def plain_text_summary(html: str, *, limit: int = DESCRIPTION_LIMIT) -> str:
    """Return a tag-free, whitespace-normalised prefix of rendered HTML.

    The rendered article is HTML; a meta description is a sentence. This is the
    shortest honest bridge between them: strip markup, collapse runs of
    whitespace, cut on the limit without leaving a trailing space.
    """
    text = _SPACE.sub(" ", _TAG.sub(" ", html or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def article_json_ld(
    *,
    title: str,
    url: str,
    description: str,
    modified: str | None = None,
    author: str | None = None,
    language: str | None = None,
) -> str:
    """Serialise schema.org Article data for a ``application/ld+json`` block.

    ``<`` is escaped so a title containing ``</script>`` cannot end the block.
    """
    payload: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "url": url,
        "description": description,
        "isPartOf": {"@type": "WebSite", "name": "Djanki", "url": url.split("/wiki/")[0] + "/"},
    }
    if modified:
        payload["dateModified"] = modified
    if author:
        payload["author"] = {"@type": "Person", "name": author}
    if language:
        payload["inLanguage"] = language
    return json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
