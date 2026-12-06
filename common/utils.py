"""Cross-package utility helpers.

Home for small, dependency-free helpers used by more than one app. Anything placed
here must not import from ``apps.*`` to keep the package usable from everywhere.
"""

from __future__ import annotations

from typing import Any
from urllib.request import ProxyHandler, Request, build_opener

_INTERNAL_OPENER = build_opener(ProxyHandler({}))
"""An opener that ignores system and environment HTTP proxy configuration."""


def internal_urlopen(url_or_request: Request | str, *, timeout: float) -> Any:
    """Open an internal-service URL without routing it through an HTTP proxy.

    Internal ``/internal/v1/`` calls carry the shared ``X-Djanki-Internal-Token``.
    Honoring an ambient proxy would expose that token to the proxy and breaks
    sidecar deployments where the service is reachable only on localhost.
    """
    return _INTERNAL_OPENER.open(url_or_request, timeout=timeout)


def actor_name(actor: Any) -> str:
    """Return the display name of an acting user for log/history columns.

    Anonymous or deleted actors are recorded as an empty string, matching the
    ``*_name`` snapshot columns on ``Revision``, ``ProtectionLog`` and ``Block``.
    """
    return getattr(actor, "username", "") or ""
