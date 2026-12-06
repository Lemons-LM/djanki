"""Extract ``{% ui %}`` keys from templates into the message registry."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.template import Engine
from django.template.base import NodeList

from apps.interface.services.messages import REGISTRY_PATH
from apps.interface.templatetags.interface_tags import UiNode


def _iter_nodes(nodelist: NodeList):
    """Yield every node, descending through the common container attributes."""
    for node in nodelist:
        yield node
        values = getattr(node, "__dict__", {}).values()
        for value in values:
            if isinstance(value, NodeList):
                yield from _iter_nodes(value)
            elif isinstance(value, (list, tuple)):
                for item in value:
                    if isinstance(item, NodeList):
                        yield from _iter_nodes(item)
                    elif isinstance(item, tuple):
                        for part in item:
                            if isinstance(part, NodeList):
                                yield from _iter_nodes(part)


def _literal(expression) -> str | None:
    """Return a compiled expression's literal string, or ``None``."""
    if expression is None:
        return None
    if getattr(expression, "filters", None):
        return None
    value = getattr(expression, "var", None)
    return value if isinstance(value, str) else None


_PY_CALL = re.compile(
    r"\b(ui|_ui|_)\s*\(\s*(?P<key>\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')"
    r"(?:\s*,\s*(?P<default>\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'))?"
)
"""Match ``ui("...")`` and the ``ui_lazy as _`` alias in Python modules."""


def _merge(found: dict[str, str], key: str, default: str) -> None:
    """Add one key, failing when two sources disagree about its default."""
    existing = found.get(key)
    if existing is not None and existing != default:
        raise CommandError(f"Key {key!r} has conflicting defaults: {existing!r} and {default!r}")
    found[key] = default


def _python_literals(path: Path) -> list[tuple[str, str]]:
    """Return ``(key, default)`` pairs from a UI-aware Python module."""
    text = path.read_text(encoding="utf-8")
    if "apps.interface.services.messages import" not in text:
        return []
    pairs: list[tuple[str, str]] = []
    for match in _PY_CALL.finditer(text):
        try:
            key = ast.literal_eval(match.group("key"))
            default = ast.literal_eval(match.group("default")) if match.group("default") else key
        except (SyntaxError, ValueError):
            continue
        if isinstance(key, str) and isinstance(default, str):
            pairs.append((key, default))
    return pairs


def extract_messages() -> dict[str, str]:
    """Compile every template and scan UI-aware Python modules for literals.

    Raises:
        CommandError: If one key is declared with two different defaults, which
            makes the registry ambiguous.
    """
    base = Path(settings.BASE_DIR)
    engine = Engine.get_default()
    found: dict[str, str] = {}
    for path in sorted(base.glob("apps/**/templates/**/*.html")):
        try:
            template = engine.from_string(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise CommandError(f"Could not compile {path}: {exc}") from exc
        for node in _iter_nodes(template.nodelist):
            if not isinstance(node, UiNode):
                continue
            key = _literal(node.key_expression)
            if not key:
                continue
            _merge(found, key, _literal(node.default_expression) or key)

    for path in sorted(base.glob("apps/**/*.py")):
        if (
            "migrations" in path.parts
            or "tests" in path.parts
            or path.name == "extract_interface_messages.py"
        ):
            continue
        for key, default in _python_literals(path):
            _merge(found, key, default)
    return found


class Command(BaseCommand):
    """Regenerate ``apps/interface/contracts/messages.json``."""

    help = "Extract {% ui %} keys from templates and update the message registry."

    def add_arguments(self, parser) -> None:
        """Add a check-only flag for CI."""
        parser.add_argument(
            "--check",
            action="store_true",
            dest="check_only",
            help="Fail if the registry on disk is stale.",
        )

    def handle(self, *args, **options) -> None:
        """Write or compare the generated registry."""
        messages = extract_messages()
        rendered = json.dumps(messages, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if options["check_only"]:
            try:
                current = REGISTRY_PATH.read_text(encoding="utf-8")
            except FileNotFoundError:
                current = ""
            if current != rendered:
                raise CommandError(
                    "The interface message registry is stale; run "
                    "manage.py extract_interface_messages"
                )
            self.stdout.write(f"messages={len(messages)} up-to-date")
            return

        REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
        REGISTRY_PATH.write_text(rendered, encoding="utf-8")
        self.stdout.write(f"messages={len(messages)} written={REGISTRY_PATH}")
