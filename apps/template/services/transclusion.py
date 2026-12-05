"""Bounded wikitext template expansion."""

from __future__ import annotations

import ast
import operator
from dataclasses import dataclass
from typing import Literal

from apps.core.constants import SlotRole
from apps.core.exceptions import InvalidTitle, PageNotFound, RedirectLoop
from apps.core.namespaces import TEMPLATE
from apps.core.permissions import can
from apps.core.services.revisions import get_revision_state
from apps.core.services.titles import resolve_title

MAX_TEMPLATE_NESTING = 10
MAX_TEMPLATE_EXPANSIONS = 200
MAX_EXPANDED_CHARS = 500_000


@dataclass
class _ExpansionBudget:
    """Mutable expansion counter and size cap preventing exponential template bombs."""

    max_expansions: int = MAX_TEMPLATE_EXPANSIONS
    max_chars: int = MAX_EXPANDED_CHARS
    expansions: int = 0

    def consume_expansion(self) -> bool:
        """Consume one expansion slot, returning ``False`` once exhausted."""
        if self.expansions >= self.max_expansions:
            return False
        self.expansions += 1
        return True


def expand_templates(
    wikitext: str,
    *,
    user,
    max_depth: int = 10,
    context_title: str | None = None,
) -> str:
    """Expand readable templates and parser functions in ``wikitext``.

    Unknown, unreadable and cyclic template invocations are omitted. Parameters
    support positional values, named values and defaults. Common parser functions
    (``#if``, ``#ifeq``, ``#switch``, ``#expr``, ``#ifexist``) and magic words
    (page/site names, counts) are evaluated; ``context_title`` supplies the page
    title for page-dependent magic words.
    """
    if max_depth < 1:
        return wikitext
    return _expand(
        wikitext,
        user=user,
        stack=frozenset(),
        depth=0,
        max_depth=min(max_depth, MAX_TEMPLATE_NESTING),
        context_title=context_title,
        budget=_ExpansionBudget(),
    )


def _expand(
    wikitext: str,
    *,
    user,
    stack: frozenset[int],
    depth: int,
    max_depth: int,
    context_title: str | None,
    budget: _ExpansionBudget,
) -> str:
    """Expand one level, recursively resolving nested template invocations."""
    if depth >= max_depth:
        return wikitext

    output: list[str] = []
    output_len = 0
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
        chunk = wikitext[cursor:index]
        output.append(chunk)
        output_len += len(chunk)
        if output_len >= budget.max_chars or not budget.consume_expansion():
            output.append(wikitext[index:])
            return "".join(output)[: budget.max_chars]
        body = wikitext[index + 2 : invocation_end - 2]
        expanded_piece = _expand_invocation(
            body,
            user=user,
            stack=stack,
            depth=depth,
            max_depth=max_depth,
            context_title=context_title,
            budget=budget,
        )
        remaining = budget.max_chars - output_len
        if len(expanded_piece) > remaining:
            output.append(expanded_piece[:remaining])
            return "".join(output)
        output.append(expanded_piece)
        output_len += len(expanded_piece)
        cursor = invocation_end
        index = invocation_end
    tail = wikitext[cursor:]
    remaining = max(0, budget.max_chars - output_len)
    output.append(tail[:remaining])
    return "".join(output)


def _expand_invocation(
    body: str,
    *,
    user,
    stack: frozenset[int],
    depth: int,
    max_depth: int,
    context_title: str | None,
    budget: _ExpansionBudget,
) -> str:
    """Resolve and expand one balanced invocation."""
    name, *arguments = _split_top_level(body, "|")
    name = name.strip()
    lowered = name.casefold()
    if lowered.startswith("#"):
        function_name, separator, first_argument = name.partition(":")
        function_arguments = ([first_argument] if separator else []) + arguments
        return _expand_function(
            function_name.casefold(),
            function_arguments,
            user=user,
            stack=stack,
            depth=depth,
            max_depth=max_depth,
            context_title=context_title,
            budget=budget,
        )
    if lowered in _MAGIC_WORDS:
        return _MAGIC_WORDS[lowered](context_title)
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
        context_title=context_title,
        budget=budget,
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


_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _expand_function(
    name: str,
    arguments: list[str],
    *,
    user,
    stack: frozenset[int],
    depth: int,
    max_depth: int,
    context_title: str | None,
    budget: _ExpansionBudget,
) -> str:
    """Evaluate one parser function invocation lazily with bounded recursion depth."""

    def eval_text(raw: str) -> str:
        return _expand(
            raw,
            user=user,
            stack=stack,
            depth=depth + 1,
            max_depth=max_depth,
            context_title=context_title,
            budget=budget,
        )

    def eval_arg(index: int) -> str:
        if index >= len(arguments):
            return ""
        return eval_text(arguments[index])

    if name == "#if":
        condition = eval_arg(0).strip()
        return eval_arg(1) if condition else eval_arg(2)
    if name == "#ifeq":
        if len(arguments) < 3:
            return ""
        left, right = eval_arg(0).strip(), eval_arg(1).strip()
        try:
            equal = float(left) == float(right)
        except ValueError:
            equal = left == right
        return eval_arg(2) if equal else eval_arg(3)
    if name == "#switch":
        if not arguments:
            return ""
        target = eval_arg(0).strip()
        default_raw = ""
        for argument in arguments[1:]:
            parts = _split_top_level(argument, "=")
            if len(parts) > 1:
                case = eval_text(parts[0]).strip()
                value_raw = "=".join(parts[1:])
                if case.casefold() == "#default":
                    default_raw = value_raw
                elif case == target:
                    return eval_text(value_raw)
            else:
                default_raw = argument
        return eval_text(default_raw) if default_raw else ""
    if name == "#expr":
        return _evaluate_expression(eval_arg(0))
    if name == "#ifexist":
        if len(arguments) < 2:
            return ""
        title = eval_arg(0).strip()
        try:
            resolution = resolve_title(title, 0)
        except (InvalidTitle, PageNotFound, RedirectLoop):
            exists = False
        else:
            exists = can(user, "read", resolution.page)
        return eval_arg(1) if exists else eval_arg(2)
    return ""


def _evaluate_expression(text: str) -> str:
    """Evaluate a small arithmetic expression safely, or return an empty string."""
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError:
        return ""

    def walk(node) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            # The allowed operator nodes all follow the same binary numeric signature.
            return _BINOPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](walk(node.operand))  # type: ignore[operator]
        raise ValueError("unsupported expression")

    try:
        value = walk(tree)
    except (ValueError, ZeroDivisionError, TypeError, OverflowError):
        return ""
    if value.is_integer():
        return str(int(value))
    return f"{value:.10g}"


def _sitename() -> str:
    """Return the configured site name."""
    from apps.core.models.site import SiteConfig

    return SiteConfig.get_solo().site_name


def _page_count() -> str:
    """Return the live page count."""
    from apps.core.models.page import Page

    return str(Page.objects.filter(is_deleted=False).count())


def _file_count() -> str:
    """Return the live file count."""
    from apps.file.models import File

    return str(File.objects.filter(is_deleted=False).count())


def _split_magic_title(title: str | None) -> tuple[str, str]:
    """Return ``(namespace, page)`` for a full title."""
    if not title:
        return "", ""
    namespace, separator, page = title.partition(":")
    return (namespace, page) if separator else ("", title)


def _pagename(title: str | None) -> str:
    """Return the page part of a title."""
    return _split_magic_title(title)[1]


def _namespace(title: str | None) -> str:
    """Return the namespace prefix of a title."""
    return _split_magic_title(title)[0]


def _basepagename(title: str | None) -> str:
    """Return the page name without its last subpage component."""
    return _pagename(title).rsplit("/", 1)[0]


def _subpagename(title: str | None) -> str:
    """Return the last subpage component."""
    return _pagename(title).rsplit("/", 1)[-1]


_MAGIC_WORDS = {
    "!": lambda title: "|",
    "pagename": _pagename,
    "fullpagename": lambda title: title or "",
    "namespace": _namespace,
    "basepagename": _basepagename,
    "subpagename": _subpagename,
    "sitename": lambda title: _sitename(),
    "numberofpages": lambda title: _page_count(),
    "numberoffiles": lambda title: _file_count(),
}
