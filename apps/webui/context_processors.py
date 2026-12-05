"""Template context shared by every server-rendered page."""

from __future__ import annotations

from django.http import HttpRequest
from django.utils.translation import get_language

FRAGMENT_HEADER = "X-Djanki-Fragment"
"""Request header asking for the content region alone.

The browser client sends it on client-side navigations so the same URL serves a
whole page for a link, a reload or a read by a crawler, and a fragment for a
History API transition. No route changes, no second view layer.
"""


def fragment_base(request: HttpRequest) -> dict[str, str]:
    """Choose the base template: fragment shell for History API requests.

    Ordinary navigations get an empty mapping, so page templates extend
    ``webui/base.html`` through the ``default`` filter.
    """
    if request.headers.get(FRAGMENT_HEADER) == "1":
        return {"base_template": "webui/_fragment.html"}
    return {}


def page_meta(request: HttpRequest) -> dict[str, str]:
    """Provide the head defaults every page needs.

    The canonical URL drops the query string: ``?page=2`` and ``?diff=…`` are
    views of the same document, not documents of their own.
    """
    return {
        "canonical_url": request.build_absolute_uri(request.path),
        "page_language": get_language() or "",
    }
