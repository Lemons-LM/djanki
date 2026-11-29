"""The first wikitext engine: redirect and link extraction.

The engine is deliberately minimal — it implements the ``WikitextParser`` boundary
defined by ``apps.core.services.parser`` and covers the facts core needs today
(redirect detection). Template expansion, transclusion and full grammar parsing are
tracked in ``docs/todo.md`` and plug in behind the same interface.
"""

from __future__ import annotations

import re

from apps.core.services.parser import ParsedWikitext

# MediaWiki accepts #REDIRECT (any case, optional colon) and the Chinese alias
# #重定向; the directive must be the first thing in the document.
_REDIRECT_RE = re.compile(
    r"^\s*#(?:REDIRECT|重定向)\s*:?\s*\[\[(?P<target>[^\]\[]+)\]\]", re.IGNORECASE
)
_LINK_RE = re.compile(r"\[\[(?P<target>[^\]\[\|]+)(?:\|[^\]\[]*)?\]\]")


class RegexWikitextParser:
    """A regex-based parser satisfying the core ``WikitextParser`` boundary."""

    def parse(self, wikitext: str) -> ParsedWikitext:
        """Extract the redirect directive and wiki links from ``wikitext``."""
        redirect_match = _REDIRECT_RE.match(wikitext or "")
        redirect_target: str | None = None
        if redirect_match is not None:
            redirect_target = redirect_match.group("target").strip()
            if not redirect_target:
                redirect_target = None

        link_targets: list[str] = []
        for match in _LINK_RE.finditer(wikitext or ""):
            target = match.group("target").strip()
            if target:
                link_targets.append(target)

        return ParsedWikitext(
            redirect_target=redirect_target,
            link_targets=link_targets,
        )
