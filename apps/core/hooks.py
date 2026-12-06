"""Named synchronous hook registry for domain-service extension points."""

from __future__ import annotations

from typing import Any
from collections.abc import Callable

HOOK_NAMES = frozenset(
    {
        "operation",
        "page.created",
        "page.edited",
        "page.moved",
        "page.deleted",
        "page.restored",
        "page.protected",
        "page.patrolled",
        "user.blocked",
        "user.unblocked",
        "user.rights_changed",
        "file.uploaded",
        "file.moved",
    }
)

Hook = Callable[..., object]
_REGISTRATIONS: dict[str, dict[str, Hook]] = {}


def register_hook(hook_name: str, registration_name: str, callback: Hook) -> None:
    """Register or replace one named handler for a documented hook point."""
    if hook_name not in HOOK_NAMES:
        raise ValueError(f"Unknown hook name: {hook_name}")
    if not registration_name.strip():
        raise ValueError("A hook registration name is required")
    if not callable(callback):
        raise TypeError("Hook callbacks must be callable")
    _REGISTRATIONS.setdefault(hook_name, {})[registration_name] = callback


def unregister_hook(hook_name: str, registration_name: str) -> bool:
    """Remove a named hook registration, returning whether one existed."""
    if hook_name not in HOOK_NAMES:
        raise ValueError(f"Unknown hook name: {hook_name}")
    handlers = _REGISTRATIONS.get(hook_name)
    if handlers is None or registration_name not in handlers:
        return False
    del handlers[registration_name]
    if not handlers:
        del _REGISTRATIONS[hook_name]
    return True


def dispatch_hook(hook_name: str, **context: Any) -> None:
    """Run registered handlers synchronously in registration order."""
    if hook_name not in HOOK_NAMES:
        raise ValueError(f"Unknown hook name: {hook_name}")
    for callback in _REGISTRATIONS.get(hook_name, {}).values():
        callback(**context)


def registered_hooks() -> dict[str, tuple[str, ...]]:
    """Return registered handler names by hook point for diagnostics."""
    return {name: tuple(handlers) for name, handlers in _REGISTRATIONS.items()}


def emit_operation(
    event: str,
    *,
    target_type: str,
    target_id: int | None,
    actor,
    target_title: str = "",
    reason: str = "",
    details: dict[str, object] | None = None,
) -> None:
    """Dispatch a lifecycle hook and its unified operation-log event."""
    context = {
        "event": event,
        "target_type": target_type,
        "target_id": target_id,
        "actor": actor,
        "target_title": target_title,
        "reason": reason,
        "details": details or {},
    }
    dispatch_hook(event, **context)
    dispatch_hook("operation", **context)
