"""The first wikitext HTML renderer: headings, links, lists and emphasis.

The renderer is deliberately small and safe. It escapes every input character and
only emits the tags it generates: ``p``, ``h1``-``h6``, ``ul``, ``ol``, ``li``,
``a``, ``strong`` and ``em``. Raw HTML in the source is never passed through.
Templates are expanded before rendering by ``apps.template``.

The contract is ``docs/contracts/render-v1.md``; the canonical cases are
``apps/parser/contracts/render-v1.json``. Full MediaWiki rendering (tables,
definitions, image/file links) is future work.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import quote

from django.utils.html import escape

from apps.core.namespaces import namespace_name

_LIST_RE = re.compile(r"^(?P<marks>[*#]+)\s*(?P<text>.*)$")
_DEFINITION_RE = re.compile(r"^(?P<mark>[;:])\s*(?P<text>.*)$")
_INLINE_LINK_RE = re.compile(
    r"\[\[(?P<target>[^\[\]|]+)(?:\|(?P<label>[^\[\]]*))?\]\]"
    r"|\[(?P<url>https?://[^\s\]]+)(?:\s+(?P<external_label>[^\]]+))?\]"
)
_EMPHASIS_RE = re.compile(r"('''.*?'''|''.*?'')", re.DOTALL)


@dataclass
class _ListItem:
    """One list item with an optional nested list."""

    text: str
    children: "_ListBlock | None" = None


@dataclass
class _ListBlock:
    """One rendered list level."""

    kind: str
    items: list[_ListItem] = field(default_factory=list)


def parse_heading(line: str) -> tuple[int, str] | None:
    """Return ``(level, text)`` for a heading line, or ``None``.

    The scan is linear and uses no backtracking regex, so a hostile document
    cannot force quadratic work.
    """
    stripped = line.strip()
    if len(stripped) < 3 or stripped[0] != "=":
        return None
    level = 0
    while level < len(stripped) and stripped[level] == "=":
        level += 1
    if level > 6 or level == len(stripped):
        return None
    closing = 0
    end = len(stripped)
    while end - closing - 1 >= level and stripped[end - closing - 1] == "=":
        closing += 1
    if closing != level:
        return None
    text = stripped[level : end - closing].strip()
    if not text:
        return None
    return level, text


def render_wikitext_html(
    wikitext: str,
    *,
    link_prefix: str = "/wiki/",
    image_map: Mapping[str, str] | None = None,
) -> str:
    """Render one wikitext document to escaped HTML.

    ``link_prefix`` is prepended to internal-link targets; the default matches the
    browser route. Every source character outside generated tags is escaped.
    """
    image_map = image_map or {}
    text = (wikitext or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[str] = []
    paragraph: list[str] = []
    list_lines: list[tuple[str, str]] = []
    definition_lines: list[tuple[str, str]] = []

    def flush_paragraph() -> None:
        if paragraph:
            body = "\n".join(
                _render_inline(line, link_prefix, image_map) for line in paragraph
            ).strip()
            if body:
                blocks.append(f"<p>{body}</p>")
            paragraph.clear()

    def flush_list() -> None:
        if list_lines:
            blocks.append(_render_list(list_lines, link_prefix, image_map))
            list_lines.clear()

    def flush_definitions() -> None:
        if definition_lines:
            blocks.append(_render_definitions(definition_lines, link_prefix, image_map))
            definition_lines.clear()

    lines = text.split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip():
            flush_paragraph()
            flush_list()
            flush_definitions()
            continue

        if line.strip().startswith("{|"):
            flush_paragraph()
            flush_list()
            flush_definitions()
            table_lines = [line]
            depth = 1
            while index < len(lines):
                table_lines.append(lines[index])
                stripped_line = lines[index].strip()
                if stripped_line.startswith("{|"):
                    depth += 1
                elif stripped_line.startswith("|}"):
                    depth -= 1
                index += 1
                if depth == 0:
                    break
            blocks.append(_render_table(table_lines, link_prefix, image_map))
            continue

        heading = parse_heading(line)
        if heading is not None:
            flush_paragraph()
            flush_list()
            flush_definitions()
            level, heading_text = heading
            body = _render_inline(heading_text, link_prefix, image_map)
            blocks.append(f"<h{level}>{body}</h{level}>")
            continue

        list_match = _LIST_RE.match(line)
        if list_match is not None:
            flush_paragraph()
            flush_definitions()
            list_lines.append((list_match.group("marks"), list_match.group("text")))
            continue

        definition_match = _DEFINITION_RE.match(line)
        if definition_match is not None:
            flush_paragraph()
            flush_list()
            definition_lines.append(
                (definition_match.group("mark"), definition_match.group("text"))
            )
            continue

        flush_list()
        flush_definitions()
        paragraph.append(line.strip())

    flush_paragraph()
    flush_list()
    flush_definitions()
    return "\n".join(blocks)


def _render_table(lines: list[str], link_prefix: str, image_map: Mapping[str, str]) -> str:
    """Render a minimal ``{| ... |}`` table, including nested tables.

    Supports ``|-`` rows, ``!`` header and ``|`` data cells split by ``!!``/``||``,
    ``|+`` captions, ``class``/``id`` attributes, and nested ``{| ... |}`` blocks
    inside the current cell.
    """
    rows: list[list[tuple[str, str | None, str]]] = []
    caption: str | None = None
    table_class: str | None = None
    table_id: str | None = None
    nested_tables: list[str] = []
    current: list[tuple[str, str | None, str]] | None = None
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        position = index
        index += 1
        if stripped.startswith("{|"):
            if position == 0:
                table_class, table_id = _table_attributes(stripped[2:])
                continue
            block: list[str] = []
            depth = 0
            while position < len(lines):
                block.append(lines[position])
                inner = lines[position].strip()
                if inner.startswith("{|"):
                    depth += 1
                elif inner.startswith("|}"):
                    depth -= 1
                position += 1
                if depth == 0:
                    break
            index = position
            if current is None:
                current = []
                rows.append(current)
            if not current:
                current.append(("td", None, ""))
            kind, cell_class, text = current[-1]
            token = f"\x00TABLE{len(nested_tables)}\x00"
            current[-1] = (kind, cell_class, f"{text} {token}".strip())
            nested_tables.append(_render_table(block, link_prefix, image_map))
            continue
        if not stripped or stripped.startswith("|}"):
            continue
        if stripped.startswith("|+"):
            caption = stripped[2:].strip()
            continue
        if stripped.startswith("|-"):
            current = []
            rows.append(current)
            continue
        if stripped.startswith("!"):
            if current is None:
                current = []
                rows.append(current)
            current.extend(_split_cell(part, "th") for part in stripped[1:].split("!!"))
            continue
        if stripped.startswith("|"):
            if current is None:
                current = []
                rows.append(current)
            current.extend(_split_cell(part, "td") for part in stripped[1:].split("||"))
            continue
        if current:
            kind, cell_class, text = current[-1]
            current[-1] = (kind, cell_class, f"{text} {stripped}".strip())

    attributes = []
    if table_class:
        attributes.append(f'class="{escape(table_class)}"')
    if table_id:
        attributes.append(f'id="{escape(table_id)}"')
    opening = f"<table {' '.join(attributes)}>" if attributes else "<table>"
    parts = [opening]
    if caption:
        parts.append(f"<caption>{_render_inline(caption, link_prefix, image_map)}</caption>")
    for row in rows:
        if not row:
            continue
        parts.append("<tr>")
        for kind, cell_class, text in row:
            rendered = _render_inline(text, link_prefix, image_map)
            for nested_index, nested_html in enumerate(nested_tables):
                rendered = rendered.replace(f"\x00TABLE{nested_index}\x00", nested_html)
            attribute = f' class="{escape(cell_class)}"' if cell_class else ""
            parts.append(f"<{kind}{attribute}>{rendered}</{kind}>")
        parts.append("</tr>")
    parts.append("</table>")
    return "".join(parts)


def _table_attributes(fragment: str) -> tuple[str | None, str | None]:
    """Return ``(class, id)`` from a table attribute fragment."""
    return _class_attribute(fragment), _id_attribute(fragment)


def _id_attribute(fragment: str) -> str | None:
    """Return the value of an ``id="..."`` fragment, if present."""
    match = re.search(r"\bid\s*=\s*[\"']([^\"']*)[\"']", fragment, re.IGNORECASE)
    return match.group(1) if match is not None else None


def _class_attribute(fragment: str) -> str | None:
    """Return the escaped-ready value of a ``class="..."`` fragment, if present."""
    match = re.search(r"class\s*=\s*[\"']([^\"']*)[\"']", fragment, re.IGNORECASE)
    return match.group(1) if match is not None else None


def _split_cell(part: str, kind: str) -> tuple[str, str | None, str]:
    """Split ``class="x" | content`` cell attributes from the cell text."""
    left, separator, right = part.partition("|")
    if separator and "=" in left and len(left) < 200:
        return kind, _class_attribute(left), right.strip()
    return kind, None, part.strip()


def _render_definitions(
    lines: list[tuple[str, str]], link_prefix: str, image_map: Mapping[str, str]
) -> str:
    """Render consecutive ``;``/``:`` lines as a definition list."""
    parts = ["<dl>"]
    for mark, text in lines:
        if mark == ";":
            term, separator, definition = text.partition(":")
            parts.append(f"<dt>{_render_inline(term.strip(), link_prefix, image_map)}</dt>")
            if separator:
                parts.append(
                    f"<dd>{_render_inline(definition.strip(), link_prefix, image_map)}</dd>"
                )
        else:
            parts.append(f"<dd>{_render_inline(text.strip(), link_prefix, image_map)}</dd>")
    parts.append("</dl>")
    return "".join(parts)


def _render_list(
    lines: list[tuple[str, str]], link_prefix: str, image_map: Mapping[str, str]
) -> str:
    """Render consecutive list lines into nested ``ul``/``ol`` blocks."""
    roots: list[_ListBlock] = []
    stack: list[tuple[int, _ListBlock]] = []
    for marks, text in lines:
        depth = len(marks)
        kind = "ul" if marks[-1] == "*" else "ol"
        while stack and stack[-1][0] > depth:
            stack.pop()
        if stack and stack[-1][0] == depth:
            block = stack[-1][1]
            if block.kind != kind:
                stack.pop()
                block = _attach_list(roots, stack, kind)
        else:
            block = _attach_list(roots, stack, kind)
        stack.append((depth, block))
        block.items.append(_ListItem(text))
    return "".join(_render_list_block(block, link_prefix, image_map) for block in roots)


def _attach_list(
    roots: list[_ListBlock], stack: list[tuple[int, _ListBlock]], kind: str
) -> _ListBlock:
    """Create a list block under the current parent item, or at the root."""
    block = _ListBlock(kind)
    if stack:
        stack[-1][1].items[-1].children = block
    else:
        roots.append(block)
    return block


def _render_list_block(block: _ListBlock, link_prefix: str, image_map: Mapping[str, str]) -> str:
    """Render one list block and its nested children."""
    items = "".join(
        f"<li>{_render_inline(item.text, link_prefix, image_map)}"
        f"{_render_list_block(item.children, link_prefix, image_map) if item.children else ''}</li>"
        for item in block.items
    )
    return f"<{block.kind}>{items}</{block.kind}>"


def _render_inline(text: str, link_prefix: str, image_map: Mapping[str, str]) -> str:
    """Render inline internal/external links and emphasis, escaping other text."""
    parts: list[str] = []
    cursor = 0
    for match in _INLINE_LINK_RE.finditer(text):
        parts.append(_render_emphasis(text[cursor : match.start()]))
        if match.group("url") is not None:
            parts.append(_render_external_link(match))
        else:
            parts.append(_render_link(match, link_prefix, image_map))
        cursor = match.end()
    parts.append(_render_emphasis(text[cursor:]))
    return "".join(parts)


def _render_image(image_url: str, filename: str, caption: str | None) -> str:
    """Render a mapped file as an image, with optional thumbnail sizing."""
    thumbnail, width, caption_text = _file_parameters(caption)
    alt = caption_text or filename
    width_attribute = f' width="{width}"' if width else ""
    image = f'<img src="{escape(image_url)}" alt="{escape(alt)}"{width_attribute}>'
    if thumbnail:
        figcaption = (
            f"<figcaption>{_render_emphasis(caption_text)}</figcaption>" if caption_text else ""
        )
        return f"<figure>{image}{figcaption}</figure>"
    return image


def _file_parameters(caption: str | None) -> tuple[bool, str | None, str | None]:
    """Return ``(thumbnail, width, caption_text)`` from file-link parameters."""
    if not caption:
        return False, None, None
    thumbnail = False
    width: str | None = None
    caption_text: str | None = None
    options = {
        "frame",
        "frameless",
        "border",
        "left",
        "right",
        "center",
        "none",
        "upright",
    }
    for part in caption.split("|"):
        value = part.strip()
        if not value:
            continue
        lowered = value.casefold()
        if lowered in {"thumb", "thumbnail"}:
            thumbnail = True
        elif re.fullmatch(r"\d+px", lowered):
            width = lowered[:-2]
        elif lowered in options or re.fullmatch(r"upright=\d+", lowered):
            continue
        else:
            caption_text = value
    return thumbnail, width, caption_text


def render_wiki_link(
    raw_target: str,
    caption: str | None,
    *,
    link_prefix: str = "/wiki/",
    image_map: Mapping[str, str] | None = None,
) -> str:
    """Render one wiki link (``[[Target|caption]]``) to HTML."""
    images = image_map or {}
    raw_target = (raw_target or "").strip()
    target = raw_target.split("#", 1)[0].strip()
    prefix, separator, remainder = target.partition(":")
    prefix_key = prefix.strip().replace("_", " ").casefold()
    if separator:
        category_name = (namespace_name(14) or "Category").replace("_", " ").casefold()
        if prefix_key == category_name:
            return ""
        file_names = {
            (namespace_name(6) or "File").replace("_", " ").casefold(),
            "image",
        }
        if prefix_key in file_names:
            filename = remainder.strip() or target
            image_url = images.get(filename)
            if image_url is not None:
                return _render_image(image_url, filename, caption)
            href = f"{link_prefix}{quote(target.replace(' ', '_'), safe='')}"
            return f'<a class="file" href="{escape(href)}">{_render_emphasis(filename)}</a>'
    label = (caption if caption is not None else target).strip() or target or raw_target
    if not target:
        return _render_emphasis(label)
    href = f"{link_prefix}{quote(target.replace(' ', '_'), safe='')}"
    return f'<a href="{escape(href)}">{_render_emphasis(label)}</a>'


def _render_link(match: re.Match[str], link_prefix: str, image_map: Mapping[str, str]) -> str:
    """Render one internal link from a regex match."""
    return render_wiki_link(
        match.group("target"),
        match.group("label"),
        link_prefix=link_prefix,
        image_map=image_map,
    )


def _render_external_link(match: re.Match[str]) -> str:
    """Render one ``[https://url label]`` external link (http/https only)."""
    url = match.group("url")
    label = (match.group("external_label") or "").strip() or url
    return f'<a href="{escape(url)}" rel="nofollow">{_render_emphasis(label)}</a>'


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
