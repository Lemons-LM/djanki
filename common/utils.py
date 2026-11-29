"""Cross-package utility helpers.

Home for small, dependency-free helpers used by more than one app. Anything placed
here must not import from ``apps.*`` to keep the package usable from everywhere.
"""

from __future__ import annotations

from typing import Any


def actor_name(actor: Any) -> str:
    """Return the display name of an acting user for log/history columns.

    Anonymous or deleted actors are recorded as an empty string, matching the
    ``*_name`` snapshot columns on ``Revision``, ``ProtectionLog`` and ``Block``.
    """
    return getattr(actor, "username", "") or ""
