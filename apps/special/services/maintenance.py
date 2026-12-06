"""Maintenance actions exposed by the special pages."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from apps.core.services.gc import gc_unreferenced_content
from apps.core.services.links import rebuild_link_bindings
from apps.core.services.titles import rebuild_title_bindings
from apps.file.services.usage import rebuild_file_usage_bindings
from apps.interface.services.projection import rebuild_interface_messages
from apps.property.services.categories import rebuild_category_bindings
from apps.template.services.projections import rebuild_template_bindings


@dataclass(frozen=True)
class MaintenanceAction:
    """One permission-gated maintenance command."""

    slug: str
    label: str
    description: str
    event: str
    supports_check: bool
    requires_confirm: bool
    run: Callable[[bool], dict[str, Any]]


def _report(report: object) -> dict[str, Any]:
    """Return a dataclass report as a plain dictionary."""
    return dict(vars(report))


MAINTENANCE_ACTIONS: dict[str, MaintenanceAction] = {
    "rebuild-title-bindings": MaintenanceAction(
        slug="rebuild-title-bindings",
        label="Rebuild title bindings",
        description="Reconcile TitleBinding rows with every page's current properties.",
        event="maintenance.title_bindings",
        supports_check=True,
        requires_confirm=False,
        run=lambda check_only: _report(rebuild_title_bindings(check_only=check_only)),
    ),
    "rebuild-category-bindings": MaintenanceAction(
        slug="rebuild-category-bindings",
        label="Rebuild category bindings",
        description="Reconcile CategoryBinding rows with current category properties.",
        event="maintenance.category_bindings",
        supports_check=True,
        requires_confirm=False,
        run=lambda check_only: _report(rebuild_category_bindings(check_only=check_only)),
    ),
    "rebuild-link-bindings": MaintenanceAction(
        slug="rebuild-link-bindings",
        label="Rebuild link bindings",
        description="Reconcile link and external-link projections with page text.",
        event="maintenance.link_bindings",
        supports_check=True,
        requires_confirm=False,
        run=lambda check_only: _report(rebuild_link_bindings(check_only=check_only)),
    ),
    "rebuild-file-usage": MaintenanceAction(
        slug="rebuild-file-usage",
        label="Rebuild file usage",
        description="Reconcile file-usage bindings with parsed file links.",
        event="maintenance.file_usage",
        supports_check=True,
        requires_confirm=False,
        run=lambda check_only: _report(rebuild_file_usage_bindings(check_only=check_only)),
    ),
    "rebuild-interface-messages": MaintenanceAction(
        slug="rebuild-interface-messages",
        label="Rebuild interface messages",
        description=(
            "Reconcile interface-message overrides with MediaWiki-namespace pages; "
            "reports drift in check mode and replaced rows in run mode."
        ),
        event="maintenance.interface_messages",
        supports_check=True,
        requires_confirm=False,
        run=lambda check_only: {"rows": rebuild_interface_messages(check_only=check_only)},
    ),
    "rebuild-template-bindings": MaintenanceAction(
        slug="rebuild-template-bindings",
        label="Rebuild template bindings",
        description="Reconcile transclusion bindings with current page text.",
        event="maintenance.template_bindings",
        supports_check=True,
        requires_confirm=False,
        run=lambda check_only: {"affected": rebuild_template_bindings(check_only=check_only)},
    ),
    "gc-content": MaintenanceAction(
        slug="gc-content",
        label="Garbage-collect content",
        description="Delete content rows that no revision slot references.",
        event="maintenance.gc_content",
        supports_check=True,
        requires_confirm=True,
        run=lambda check_only: _report(gc_unreferenced_content(check_only=check_only)),
    ),
}
"""All maintenance actions, keyed by route slug."""
