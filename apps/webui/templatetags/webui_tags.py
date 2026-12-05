"""Template filters used by the server-rendered wiki pages."""

from __future__ import annotations

from django import template

register = template.Library()


@register.filter
def diff_rows(unified: str) -> list[dict[str, str]]:
    """Split a unified diff into rows the template can style by kind.

    The first two lines of a unified diff are the file headers (``---``/``+++``);
    every later line is classified by its first character so additions, removals
    and context are distinguishable without parsing the diff twice in the template.
    """
    rows: list[dict[str, str]] = []
    for index, line in enumerate((unified or "").splitlines()):
        if index < 2 and line.startswith(("---", "+++")):
            kind = "meta"
        elif line.startswith("@@"):
            kind = "hunk"
        elif line.startswith("+"):
            kind = "add"
        elif line.startswith("-"):
            kind = "del"
        else:
            kind = "context"
        # The leading sign stays in the text so that copying a diff reproduces
        # it exactly as it was produced.
        rows.append({"kind": kind, "text": line})
    return rows
