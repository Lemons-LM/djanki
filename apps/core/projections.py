"""Registry of property-projection synchronizers.

Projection apps (``property`` today, later e.g. search) rebuild projections from the
``properties`` slot of every new revision. ``core`` must not import those apps — the
dependency would point the wrong way. Instead each projection app registers a
synchronizer at startup (``AppConfig.ready``) and ``core`` services call the registry
without knowing who is registered.

A synchronizer must accept keyword arguments ``page``, ``revision`` and ``properties``
and run inside the caller's transaction.
"""

from __future__ import annotations

from typing import Callable

ProjectionSync = Callable[..., None]

_REGISTRATIONS: dict[str, ProjectionSync] = {}


def register_projection_sync(name: str, sync: ProjectionSync) -> None:
    """Register a projection synchronizer under a stable name.

    Registering the same name twice replaces the previous entry, so ``ready()`` may
    run more than once (e.g. under test overrides).
    """
    _REGISTRATIONS[name] = sync


def sync_projections(*, page, revision, properties: dict) -> None:
    """Run every registered synchronizer for a new revision.

    Callers are inside ``transaction.atomic()``; a failing synchronizer rolls the
    whole revision back, keeping projections consistent with page state.
    """
    for sync in _REGISTRATIONS.values():
        sync(page=page, revision=revision, properties=properties)


def registered_projections() -> tuple[str, ...]:
    """Return the names of registered synchronizers (for diagnostics and tests)."""
    return tuple(_REGISTRATIONS)
