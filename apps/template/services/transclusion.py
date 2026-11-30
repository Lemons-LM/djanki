"""Bounded wikitext template expansion."""

from __future__ import annotations

from typing import Literal

from apps.core.constants import SlotRole
from apps.core.exceptions import InvalidTitle, PageNotFound, RedirectLoop
from apps.core.namespaces import TEMPLATE
from apps.core.permissions import can
from apps.core.services.revisions import get_revision_state
from apps.core.services.titles import resolve_title

MAX_TEMPLATE_NESTING = 10


def expand_templates(wikitext: str, *, user, max_depth: int = 10) -> str:
    """Expand readable templates in ``wikitext`` up to ``max_depth`` levels.

    Unknown, unreadable and cyclic template invocations are omitted. Parameters
    support positional values, named values and a simple default value.
    """
    if max_depth < 1:
        return wikitext
    return _expand(
        wikitext,
        user=user,
        stack=frozenset(),
        depth=0,
        max_depth=min(max_depth, MAX_TEMPLATE_NESTING),
    )


def _expand(
    wikitext: str,
    *,
    user,
    stack: frozenset[int],
    depth: int,
    max_depth: int,
) -> str:
    """Expand one level, recursively resolving nested template invocations."""
    if depth >= max_depth:
        return wikitext

    output: list[str] = []
    cursor = 0
    index = 0
    while index < len(wikitext) - 1:
        if wikitext.startswith("{{{", index):
            parameter_end = _find_construct_end(wikitext, index, "parameter")
            if parameter_end is None:
                index += 3
            else:
                index = parameter_end
            continue
        if not wikitext.startswith("{{", index):
            index += 1
            continue

        invocation_end = _find_construct_end(wikitext, index, "template")
        if invocation_end is None:
            index += 2
            continue
        output.append(wikitext[cursor:index])
        body = wikitext[index + 2 : invocation_end - 2]
        output.append(
            _expand_invocation(
                body,
                user=user,
                stack=stack,
                depth=depth,
                max_depth=max_depth,
            )
        )
        cursor = invocation_end
        index = invocation_end
    output.append(wikitext[cursor:])
    return "".join(output)


def _expand_invocation(
    body: str,
    *,
    user,
    stack: frozenset[int],
    depth: int,
    max_depth: int,
) -> str:
    """Resolve and expand one balanced invocation."""
    name, *arguments = _split_top_level(body, "|")
    try:
        resolution = resolve_title(name.strip(), TEMPLATE)
    except (InvalidTitle, PageNotFound, RedirectLoop):
        return ""
    page = resolution.page
    if page.pk in stack or not can(user, "read", page):
        return ""
    revision = page.current_revision
    if revision is None:
        return ""

    template_content = get_revision_state(revision)[SlotRole.MAIN].text
    parameters = _parse_parameters(arguments)
    substituted = _substitute_parameters(template_content, parameters)
    return _expand(
        substituted,
        user=user,
        stack=stack | {page.pk},
        depth=depth + 1,
        max_depth=max_depth,
    )


def _find_construct_end(
    wikitext: str,
    start: int,
    kind: Literal["template", "parameter"],
) -> int | None:
    """Return the offset after a balanced template or parameter construct."""
    stack = [kind]
    index = start + (3 if kind == "parameter" else 2)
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
            else:
                stack.pop()
                index += 2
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


def _split_top_level(value: str, separator: str) -> list[str]:
    """Split at a separator outside nested template/parameter constructs."""
    parts: list[str] = []
    stack: list[str] = []
    start = 0
    index = 0
    while index < len(value):
        if value.startswith("{{{", index):
            stack.append("parameter")
            index += 3
        elif value.startswith("{{", index):
            stack.append("template")
            index += 2
        elif value.startswith("}}}", index):
            if stack:
                stack.pop()
            index += 3
        elif value.startswith("}}", index):
            if stack:
                stack.pop()
            index += 2
        elif value[index] == separator and not stack:
            parts.append(value[start:index])
            index += 1
            start = index
        else:
            index += 1
    parts.append(value[start:])
    return parts


def _substitute_parameters(wikitext: str, parameters: dict[str, str]) -> str:
    """Replace simple positional and named parameter constructs."""
    output: list[str] = []
    cursor = 0
    index = 0
    while index < len(wikitext) - 2:
        if not wikitext.startswith("{{{", index):
            index += 1
            continue
        end = _find_construct_end(wikitext, index, "parameter")
        if end is None:
            index += 3
            continue
        output.append(wikitext[cursor:index])
        body = wikitext[index + 3 : end - 3]
        name, *default = _split_top_level(body, "|")
        output.append(parameters.get(name.strip(), default[0] if default else ""))
        cursor = end
        index = end
    output.append(wikitext[cursor:])
    return "".join(output)


def _parse_parameters(arguments: list[str]) -> dict[str, str]:
    """Parse positional and named template argument values."""
    parameters: dict[str, str] = {}
    positional = 1
    for argument in arguments:
        name_and_value = _split_top_level(argument, "=")
        if len(name_and_value) > 1:
            name, value = name_and_value[0], "=".join(name_and_value[1:])
            parameters[name.strip()] = value.strip()
        else:
            parameters[str(positional)] = argument.strip()
            positional += 1
    return parameters
