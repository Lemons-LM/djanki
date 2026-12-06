"""Site-wide interface assets published as ``MediaWiki:`` pages."""

from __future__ import annotations

from django.http import HttpRequest

from apps.interface.services.messages import site_asset


def interface_assets(request: HttpRequest) -> dict[str, str]:
    """Expose ``MediaWiki:Common.css`` and ``MediaWiki:Common.js`` to templates.

    Both are trusted interface-admin content, exactly like MediaWiki's Common.css
    and Common.js. They are language-neutral and not escaped; the base template
    decides where they are injected.
    """
    return {
        "site_css": site_asset("Common.css"),
        "site_js": site_asset("Common.js"),
    }
