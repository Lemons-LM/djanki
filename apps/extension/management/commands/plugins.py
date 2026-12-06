"""List loaded plugins and hook implementations."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.extension.plugins import plugin_summary
from common.hooks import hook_registry


class Command(BaseCommand):
    """Report the plugin manifest and the process-wide hook registry."""

    help = "List loaded plugins, their manifests and registered hook implementations."

    def add_arguments(self, parser) -> None:
        """Add output-format and health-check flags."""
        parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
        parser.add_argument(
            "--hooks",
            action="store_true",
            help="List every declared hook spec and its implementations.",
        )
        parser.add_argument(
            "--check",
            action="store_true",
            help="Exit non-zero if any plugin is disabled or failed.",
        )

    def handle(self, *args, **options) -> None:
        """Print the requested report and optionally fail on plugin errors."""
        summary = plugin_summary()
        if options["check"] and any(not entry["enabled"] or entry["error"] for entry in summary):
            raise CommandError("One or more plugins are disabled or failed to set up")

        hooks = self._hooks() if options["hooks"] else []
        if options["json"]:
            payload = {"plugins": summary, "hooks": hooks}
            self.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2))
            return

        if not summary:
            self.stdout.write("No plugins are loaded.")
        for entry in summary:
            state = "enabled" if entry["enabled"] else "disabled"
            self.stdout.write(
                f"{entry['name']} {entry['version']} [{state}; {entry['source']}] "
                f"({len(entry['implementations'])} hook implementations)"
            )
            if entry["description"]:
                self.stdout.write(f"  {entry['description'].strip()}")
            if entry["requires"]:
                self.stdout.write(f"  requires: {', '.join(entry['requires'])}")
            if entry["error"]:
                self.stdout.write(f"  error: {entry['error']}")

        if options["hooks"]:
            self.stdout.write("")
            for hook in hooks:
                self.stdout.write(f"{hook['name']} ({hook['kind']}) — {hook['description']}")
                for implementation in hook["implementations"]:
                    self.stdout.write(
                        f"  {implementation['priority']:+d} "
                        f"{implementation['plugin']}/{implementation['name']}"
                    )

    @staticmethod
    def _hooks() -> list[dict[str, Any]]:
        """Return every spec with its ordered implementations."""
        report: list[dict[str, Any]] = []
        for spec_name in hook_registry.spec_names():
            spec = hook_registry.get_spec(spec_name)
            report.append(
                {
                    "name": spec.name,
                    "kind": spec.kind.value,
                    "description": spec.description,
                    "error_policy": spec.error_policy.value,
                    "implementations": [
                        {
                            "name": implementation.name,
                            "plugin": implementation.plugin,
                            "priority": implementation.priority,
                        }
                        for implementation in hook_registry.implementations(spec_name)
                    ],
                }
            )
        return report
