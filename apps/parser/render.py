"""The first wikitext HTML renderer: headings, links, lists and emphasis.

The renderer is deliberately small and safe. It escapes every input character and
only emits the tags it generates: ``p``, ``h1``-``h6``, ``ul``, ``ol``, ``li``,
``a``, ``strong`` and ``em``. Raw HTML in the source is never passed through.
Templates are expanded before rendering by ``apps.template``.

The contract is ``docs/contracts/render-v1.md``; the canonical cases are
``apps/parser/contracts/render-v1.json``. Full MediaWiki rendering (tables,
external links, definitions, nested lists) is future work.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from django.utils.html import escape

_HEADING_RE = re.compile(r"^(?P<marks>={1,6})\s*(?P<text>.*?)\s*(?P=marks)\s*$")
_LIST_RE = re.compile(r"^(?P<marks>[*#]+)\s*(?P<text>.*)$")
_LINK_RE = re.compile(r"\[\[(?P<target>[^\[\]|]+)(?:\|(?P<label>[^\[\]]*))?\]\]")
_EMPHASIS_RE = re.compile(r"('''.*?'''|''.*?'')", re.DOTALL)


def render_wikitext_html(wikitext: str, *, link_prefix: str = "/wiki/") -> str:
    """Render one wikitext document to escaped HTML.

    ``link_prefix`` is prepended to internal-link targets; the default matches the
    browser route. Every source character outside generated tags is escaped.
    """
    text = (wikitext or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[str] = []
    paragraph: list[str] = []
    list_kind: str | None = None
    list_items: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            body = "\n".join(_render_inline(line, link_prefix) for line in paragraph)
            blocks.append(f"<p>{body}</p>")
            paragraph.clear()

    def flush_list() -> None:
        nonlocal list_kind
        if list_kind is not None:
            tag = "ul" if list_kind == "*" else "ol"
            items = "".join(f"<li>{item}</li>" for item in list_items)
            blocks.append(f"<{tag}>{items}</{tag}>")
            list_items.clear()
            list_kind = None

    for line in text.split("\n"):
        if not line.strip():
            flush_paragraph()
            flush_list()
            continue

        heading = _HEADING_RE.match(line)
        if heading is not None:
            flush_paragraph()
            flush_list()
            level = len(heading.group("marks"))
            body = _render_inline(heading.group("text"), link_prefix)
            blocks.append(f"<h{level}>{body}</h{level}>")
            continue

        list_match = _LIST_RE.match(line)
        if list_match is not None:
            flush_paragraph()
            kind = list_match.group("marks")[0]
            if list_kind is not None and kind != list_kind:
                flush_list()
            list_kind = kind
            list_items.append(_render_inline(list_match.group("text"), link_prefix))
            continue

        flush_list()
        paragraph.append(line.strip())

    flush_paragraph()
    flush_list()
    return "\n".join(blocks)


def _render_inline(text: str, link_prefix: str) -> str:
    """Render inline links and emphasis, escaping all other text."""
    parts: list[str] = []
    cursor = 0
    for match in _LINK_RE.finditer(text):
        parts.append(_render_emphasis(text[cursor : match.start()]))
        parts.append(_render_link(match, link_prefix))
        cursor = match.end()
    parts.append(_render_emphasis(text[cursor:]))
    return "".join(parts)


def _render_link(match: re.Match[str], link_prefix: str) -> str:
    """Render one ``[[target|caption]]`` link."""
    raw_target = match.group("target").strip()
    caption = match.group("label")
    target = raw_target.split("#", 1)[0].strip()
    label = (caption if caption is not None else target).strip() or target or raw_target
    if not target:
        return _render_emphasis(label)
    href = f"{link_prefix}{quote(target.replace(' ', '_'), safe='')}"
    return f'<a href="{escape(href)}">{_render_emphasis(label)}</a>'


def _render_emphasis(text: str) -> str:
    """Render ``'''bold'''`` and ``''italic''`` while escaping everything else."""
    parts: list[str] = []
    cursor = 0
    for match in _EMPHASIS_RE.finditer(text):
        parts.append(escape(text[cursor : match.start()]))
        token = match.group(0)
        if token.startswith("'''"):
            parts.append(f"<strong>{escape(token[3:-3])}</strong>")
        else:
            parts.append(f"<em>{escape(token[2:-2])}</em>")
        cursor = match.end()
    parts.append(escape(text[cursor:]))
    return "".join(parts)
