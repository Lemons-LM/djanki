"""Native Markdown rendering for Djanki pages.

Djanki's native content language is Markdown (CommonMark, with wiki links and the
template/parser-function preprocessor). Wikitext remains available for MediaWiki
compatibility imports and pages that explicitly use the ``wikitext`` content model.

Raw HTML is disabled in the Markdown parser, so source HTML is escaped. Wiki links
and CJK emphasis spans are extracted before Markdown rendering and re-inserted as
escaped generated HTML afterwards, so they cannot inject markup.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from markdown_it import MarkdownIt

from apps.parser.render import render_wiki_link

_WIKILINK_RE = re.compile(r"\[\[(?P<target>[^\[\]|]+)(?:\|(?P<label>[^\[\]]*))?\]\]")
_CJK_RE = re.compile(r"[　-〿㐀-䶿一-鿿＀-￯]")
_CJK_STRONG_RE = re.compile(r"\*\*(?P<text>[^\n]+?)\*\*")
_CJK_EM_RE = re.compile(r"(?<!\*)\*(?P<text>[^\n*]+?)\*(?!\*)")
_PLACEHOLDER = "DJANKIMARKDOWNPLACEHOLDER{}END"

_MARKDOWN = MarkdownIt("commonmark", {"html": False, "linkify": False})


def render_markdown(
    text: str,
    *,
    link_prefix: str = "/wiki/",
    image_map: Mapping[str, str] | None = None,
) -> str:
    """Render native Markdown to HTML with wiki links and CJK-safe emphasis."""
    images = image_map or {}
    replacements: list[str] = []

    def make_placeholder(value: str) -> str:
        index = len(replacements)
        replacements.append(value)
        return _PLACEHOLDER.format(index)

    def replace_link(match: re.Match[str]) -> str:
        return make_placeholder(
            render_wiki_link(
                match.group("target"),
                match.group("label"),
                link_prefix=link_prefix,
                image_map=images,
            )
        )

    prepared = _WIKILINK_RE.sub(replace_link, text)

    def replace_strong(match: re.Match[str]) -> str:
        content = match.group("text")
        if not _CJK_RE.search(content):
            return match.group(0)
        inner = _MARKDOWN.renderInline(content)
        return make_placeholder(f"<strong>{inner}</strong>")

    def replace_emphasis(match: re.Match[str]) -> str:
        content = match.group("text")
        if not _CJK_RE.search(content):
            return match.group(0)
        inner = _MARKDOWN.renderInline(content)
        return make_placeholder(f"<em>{inner}</em>")

    prepared = _CJK_STRONG_RE.sub(replace_strong, prepared)
    prepared = _CJK_EM_RE.sub(replace_emphasis, prepared)

    html = _MARKDOWN.render(prepared)
    for index, replacement in enumerate(replacements):
        html = html.replace(_PLACEHOLDER.format(index), replacement)
    return html


__all__ = ["render_markdown"]
