"""The first wikitext engine: redirect, link and template-target extraction.

The engine is deliberately minimal — it implements the ``WikitextParser`` boundary
defined by ``apps.core.services.parser`` and covers the facts core needs today
(redirect and transclusion target detection). Full grammar parsing is tracked in
``docs/todo.md`` and plugs in behind the same interface.
"""

from __future__ import annotations

import re

from apps.core.namespaces import namespace_name
from apps.core.services.parser import ParsedWikitext
from apps.parser.markdown import render_markdown
from apps.parser.render import parse_heading, render_wikitext_html

# MediaWiki accepts #REDIRECT (any case, optional colon) and the Chinese alias
# #重定向; the directive must be the first thing in the document.
_REDIRECT_RE = re.compile(
    r"^\s*#(?:REDIRECT|重定向)\s*:?\s*\[\[(?P<target>[^\]\[]+)\]\]", re.IGNORECASE
)
_LINK_RE = re.compile(r"\[\[(?P<target>[^\]\[\|]+)(?:\|[^\]\[]*)?\]\]")


class RegexWikitextParser:
    """A regex-based parser satisfying the core ``WikitextParser`` boundary."""

    def parse(self, wikitext: str) -> ParsedWikitext:
        """Extract redirect, wiki link and template targets from ``wikitext``."""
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

        template_targets = _template_targets(wikitext or "")

        return ParsedWikitext(
            redirect_target=redirect_target,
            link_targets=link_targets,
            template_targets=template_targets,
            sections=_section_headings(wikitext or ""),
            categories=_category_targets(wikitext or ""),
            images=_image_targets(wikitext or ""),
        )

    def render_html(
        self,
        wikitext: str,
        *,
        link_prefix: str = "/wiki/",
        image_map=None,
    ) -> str:
        """Render ``wikitext`` to escaped HTML through the v1 renderer."""
        return render_wikitext_html(wikitext, link_prefix=link_prefix, image_map=image_map)

    def render_markdown(
        self,
        text: str,
        *,
        link_prefix: str = "/wiki/",
        image_map=None,
    ) -> str:
        """Render native Markdown to escaped HTML."""
        return render_markdown(text, link_prefix=link_prefix, image_map=image_map)


def _section_headings(wikitext: str) -> list[str]:
    """Extract heading texts in document order, without the ``=`` marks."""
    headings: list[str] = []
    for line in wikitext.split("\n"):
        parsed = parse_heading(line)
        if parsed is not None:
            headings.append(parsed[1])
    return headings


def _category_targets(wikitext: str) -> list[str]:
    """Extract category link targets, without the registered namespace prefix."""
    name = (namespace_name(14) or "Category").replace("_", " ").casefold()
    return _namespace_link_targets(wikitext, {name})


def _image_targets(wikitext: str) -> list[str]:
    """Extract file link targets, accepting the registered name and ``Image``."""
    name = (namespace_name(6) or "File").replace("_", " ").casefold()
    return _namespace_link_targets(wikitext, {name, "image"})


def _namespace_link_targets(wikitext: str, names: set[str]) -> list[str]:
    """Return targets of ``[[Namespace:Title|...]]`` links for the given prefixes.

    This is a linear scan rather than a backtracking regex, so a malformed or
    hostile document cannot force quadratic work.
    """
    targets: list[str] = []
    index = 0
    while True:
        start = wikitext.find("[[", index)
        if start < 0:
            break
        end = wikitext.find("]]", start + 2)
        if end < 0:
            break
        inner = wikitext[start + 2 : end]
        target = inner.split("|", 1)[0].strip()
        prefix, separator, remainder = target.partition(":")
        if separator and prefix.strip().replace("_", " ").casefold() in names:
            value = remainder.strip()
            if value:
                targets.append(value)
        index = end + 2
    return targets


def _template_targets(wikitext: str) -> list[str]:
    """Extract template names from balanced invocations, including nested arguments."""
    targets: list[str] = []
    index = 0
    while index < len(wikitext) - 1:
        if wikitext.startswith("{{{", index):
            index += 3
            continue
        if not wikitext.startswith("{{", index):
            index += 1
            continue

        end = _find_template_end(wikitext, index)
        if end is not None:
            body = wikitext[index + 2 : end - 2]
            target = body.split("|", 1)[0].strip()
            if target:
                targets.append(target)
        index += 2
    return targets


def _find_template_end(wikitext: str, start: int) -> int | None:
    """Return the offset after a balanced template, or ``None`` if it is incomplete."""
    stack = ["template"]
    index = start + 2
    while index < len(wikitext):
        if wikitext.startswith("{{{", index):
            stack.append("parameter")
            index += 3
        elif wikitext.startswith("{{", index):
            stack.append("template")
            index += 2
        elif wikitext.startswith("}}}", index):
            if stack[-1] == "parameter":
                stack.pop()
                index += 3
            elif stack[-1] == "template":
                stack.pop()
                index += 2
            else:
                index += 1
        elif wikitext.startswith("}}", index):
            if stack[-1] == "template":
                stack.pop()
                index += 2
            else:
                index += 1
        else:
            index += 1
        if not stack:
            return index
    return None
