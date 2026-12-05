"""Test-only outbox sinks shared by management-command tests."""

from __future__ import annotations

CAPTURED: list[dict[str, object]] = []


def collect(envelope: dict[str, object]) -> None:
    """Append one delivered envelope to the module-level capture list."""
    CAPTURED.append(envelope)
