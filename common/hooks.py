"""Typed, ordered hook contracts shared by the domain and the plugin host.

This module is deliberately free of ``apps.*`` imports: it is the language-neutral
contract layer between core services, the web UI and plugins. Domain apps register
implementations; the plugin host loads them from Django apps or entry points.

Two kinds of hook exist:

``action``
    A side effect. Handlers receive keyword arguments named by the spec and return
    nothing. Failures propagate by default so a hook that runs inside a domain
    transaction can roll the transaction back.

``filter``
    A value transform. Handlers receive the current value positionally and keyword
    arguments from the spec, and return a replacement (or ``None`` to leave the
    value unchanged). Filters run in priority order, lowest priority first.

``first``
    Like a filter, but the first non-``None`` result wins and later handlers are
    skipped. Used for lookups where a plugin may answer a question.

The registry is process-local and populated at startup. It is intentionally not a
message queue or a database-backed event bus: hooks run synchronously in the
caller's transaction. Durable cross-process notification belongs to the
transactional outbox instead.
"""

from __future__ import annotations

import inspect
import logging
import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

logger = logging.getLogger("djanki.hooks")


class HookKind(StrEnum):
    """The result semantics of a hook contract."""

    ACTION = "action"
    FILTER = "filter"
    FIRST = "first"


class ErrorPolicy(StrEnum):
    """What happens when one implementation raises."""

    PROPAGATE = "propagate"
    ISOLATE = "isolate"


class HookError(ValueError):
    """Base class for hook registry errors.

    Subclasses ``ValueError`` so callers that validated hook names long before the
    typed registry existed keep raising the same exception family.
    """


class HookRegistrationError(HookError):
    """A hook implementation or specification is invalid."""


class UnknownHookError(HookError):
    """A hook name was used that no application declared."""


@dataclass(frozen=True, slots=True)
class HookSpec:
    """The declared contract for one hook point.

    ``parameters`` names the keyword arguments every action handler must accept
    (unless it declares ``**kwargs``). Filters additionally receive ``value`` as
    their first positional argument. The names are documentation and a startup
    check against typos; they are not a runtime type system.
    """

    name: str
    kind: HookKind
    description: str
    parameters: tuple[str, ...] = ()
    error_policy: ErrorPolicy = ErrorPolicy.PROPAGATE
    since: str = "1"


@dataclass(frozen=True, slots=True)
class HookImplementation:
    """One registered handler for one hook point."""

    spec: str
    name: str
    plugin: str
    callback: Callable[..., object]
    priority: int = 0
    sequence: int = 0
    metadata: Mapping[str, object] = field(default_factory=dict)

    @property
    def sort_key(self) -> tuple[int, int]:
        """Return the execution key; equal priorities keep registration order."""
        return (self.priority, self.sequence)


# Built-in contracts. Applications may add their own specs at import time; the
# built-in set covers domain lifecycle events and the cross-cutting filters used by
# the web UI and search.
_OPERATION_PARAMETERS = (
    "event",
    "target_type",
    "target_id",
    "actor",
    "target_title",
    "reason",
    "details",
)

BUILTIN_SPECS: tuple[HookSpec, ...] = (
    HookSpec(
        name="operation",
        kind=HookKind.ACTION,
        description="One normalized operation-log event; every lifecycle event also emits this.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.created",
        kind=HookKind.ACTION,
        description="A page and its first revision were created.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.edited",
        kind=HookKind.ACTION,
        description="A new revision became the page's current revision.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.moved",
        kind=HookKind.ACTION,
        description="A page title was renamed.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.deleted",
        kind=HookKind.ACTION,
        description="A page was soft-deleted.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.restored",
        kind=HookKind.ACTION,
        description="A soft-deleted page was restored.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.protected",
        kind=HookKind.ACTION,
        description="A page protection level changed.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="page.patrolled",
        kind=HookKind.ACTION,
        description="A revision was marked patrolled.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="user.blocked",
        kind=HookKind.ACTION,
        description="A user, IP address or range was blocked.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="user.unblocked",
        kind=HookKind.ACTION,
        description="A block was lifted.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="user.rights_changed",
        kind=HookKind.ACTION,
        description="A user's group membership changed.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="file.uploaded",
        kind=HookKind.ACTION,
        description="A file revision was uploaded.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="file.moved",
        kind=HookKind.ACTION,
        description="A file was renamed.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="interface.message_saved",
        kind=HookKind.ACTION,
        description="An interface message override was projected from a page revision.",
        parameters=_OPERATION_PARAMETERS,
    ),
    HookSpec(
        name="interface.text",
        kind=HookKind.FILTER,
        description="Transform resolved interface text before it is rendered.",
        parameters=("value", "key", "language", "params"),
    ),
    HookSpec(
        name="render.html",
        kind=HookKind.FILTER,
        description="Transform rendered page HTML before it is placed in the document.",
        parameters=("value", "page", "content_model"),
    ),
    HookSpec(
        name="search.query",
        kind=HookKind.FILTER,
        description="Transform a user's search query before the backend runs it.",
        parameters=("value", "user"),
    ),
)


class HookRegistry:
    """A thread-safe registry of hook specifications and implementations."""

    def __init__(self) -> None:
        """Create an empty registry with no specs or implementations."""
        self._lock = threading.RLock()
        self._specs: dict[str, HookSpec] = {}
        self._implementations: dict[str, dict[str, HookImplementation]] = {}
        self._sequence = 0

    def add_spec(self, spec: HookSpec) -> None:
        """Declare a hook contract. Re-declaring the same name replaces it."""
        if not spec.name.strip():
            raise HookRegistrationError("A hook spec needs a non-empty name")
        with self._lock:
            self._specs[spec.name] = spec

    def add_specs(self, specs: Iterable[HookSpec]) -> None:
        """Declare several hook contracts at once."""
        for spec in specs:
            self.add_spec(spec)

    def get_spec(self, name: str) -> HookSpec:
        """Return a declared spec, raising ``UnknownHookError`` if absent."""
        try:
            return self._specs[name]
        except KeyError as exc:
            raise UnknownHookError(f"Unknown hook: {name}") from exc

    def spec_names(self) -> tuple[str, ...]:
        """Return every declared hook name, sorted."""
        with self._lock:
            return tuple(sorted(self._specs))

    def register(
        self,
        spec_name: str,
        name: str,
        callback: Callable[..., object],
        *,
        plugin: str = "app",
        priority: int = 0,
        metadata: Mapping[str, object] | None = None,
    ) -> HookImplementation:
        """Register or replace one named implementation.

        Replacing a name keeps its position among equal-priority implementations,
        which makes idempotent ``AppConfig.ready()`` registrations deterministic.
        """
        spec = self.get_spec(spec_name)
        if not name.strip():
            raise HookRegistrationError("A hook implementation needs a non-empty name")
        if not callable(callback):
            raise HookRegistrationError("Hook implementations must be callable")
        self._validate_signature(spec, callback)

        with self._lock:
            self._sequence += 1
            existing = self._implementations.get(spec_name, {}).get(name)
            implementation = HookImplementation(
                spec=spec_name,
                name=name,
                plugin=plugin,
                callback=callback,
                priority=priority,
                # Replacing a name keeps its original slot among equal priorities,
                # so re-running ready() does not reorder the pipeline.
                sequence=existing.sequence if existing is not None else self._sequence,
                metadata=dict(metadata or {}),
            )
            self._implementations.setdefault(spec_name, {})[name] = implementation
        return implementation

    def unregister(self, spec_name: str, name: str) -> bool:
        """Remove one implementation, returning whether it existed."""
        with self._lock:
            implementations = self._implementations.get(spec_name)
            if not implementations or name not in implementations:
                return False
            del implementations[name]
            if not implementations:
                del self._implementations[spec_name]
            return True

    def implementations(self, spec_name: str | None = None) -> tuple[HookImplementation, ...]:
        """Return implementations in execution order, optionally for one spec."""
        with self._lock:
            if spec_name is not None:
                self.get_spec(spec_name)
                entries = list(self._implementations.get(spec_name, {}).values())
            else:
                entries = [
                    implementation
                    for implementations in self._implementations.values()
                    for implementation in implementations.values()
                ]
        return tuple(sorted(entries, key=lambda implementation: implementation.sort_key))

    def emit(self, spec_name: str, **context: Any) -> None:
        """Run an action hook in priority order.

        The default ``propagate`` policy lets the caller's exception escape, which is
        what keeps a transaction consistent. ``isolate`` logs and continues so one
        misbehaving observer cannot fail a write.
        """
        spec = self.get_spec(spec_name)
        if spec.kind is not HookKind.ACTION:
            raise HookRegistrationError(f"{spec_name} is not an action hook")
        for implementation in self.implementations(spec_name):
            try:
                implementation.callback(**context)
            except Exception:
                if spec.error_policy is ErrorPolicy.ISOLATE:
                    logger.exception(
                        "Hook %s implementation %s failed (isolated)",
                        spec_name,
                        implementation.name,
                    )
                    continue
                raise

    def apply_filters(self, spec_name: str, value: Any, **context: Any) -> Any:
        """Run a filter hook and return the final value."""
        spec = self.get_spec(spec_name)
        if spec.kind is not HookKind.FILTER:
            raise HookRegistrationError(f"{spec_name} is not a filter hook")
        current = value
        for implementation in self.implementations(spec_name):
            try:
                result = implementation.callback(current, **context)
            except Exception:
                if spec.error_policy is ErrorPolicy.ISOLATE:
                    logger.exception(
                        "Filter %s implementation %s failed (isolated)",
                        spec_name,
                        implementation.name,
                    )
                    continue
                raise
            if result is not None:
                current = result
        return current

    def first_result(self, spec_name: str, **context: Any) -> Any:
        """Return the first non-``None`` result from a ``first`` hook."""
        spec = self.get_spec(spec_name)
        if spec.kind is not HookKind.FIRST:
            raise HookRegistrationError(f"{spec_name} is not a first-result hook")
        for implementation in self.implementations(spec_name):
            try:
                result = implementation.callback(**context)
            except Exception:
                if spec.error_policy is ErrorPolicy.ISOLATE:
                    logger.exception(
                        "Hook %s implementation %s failed (isolated)",
                        spec_name,
                        implementation.name,
                    )
                    continue
                raise
            if result is not None:
                return result
        return None

    def clear(self) -> None:
        """Remove all implementations and specs. Intended for tests."""
        with self._lock:
            self._specs.clear()
            self._implementations.clear()
            self._sequence = 0

    def _validate_signature(self, spec: HookSpec, callback: Callable[..., object]) -> None:
        """Fail early when a handler cannot accept the spec's keyword arguments."""
        try:
            signature = inspect.signature(callback)
        except (TypeError, ValueError):
            return
        parameters = signature.parameters
        if any(
            parameter.kind is inspect.Parameter.VAR_KEYWORD for parameter in parameters.values()
        ):
            return
        accepted = {
            name
            for name, parameter in parameters.items()
            if parameter.kind
            in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
        }
        missing = set(spec.parameters) - accepted
        if missing:
            raise HookRegistrationError(
                f"Hook {spec.name} implementation {callback!r} does not accept "
                f"required parameter(s): {', '.join(sorted(missing))}"
            )


hook_registry = HookRegistry()
"""The process-wide hook registry."""

hook_registry.add_specs(BUILTIN_SPECS)


def apply_filters(spec_name: str, value: Any, **context: Any) -> Any:
    """Convenience wrapper around :meth:`HookRegistry.apply_filters`."""
    return hook_registry.apply_filters(spec_name, value, **context)


def emit(spec_name: str, **context: Any) -> None:
    """Convenience wrapper around :meth:`HookRegistry.emit`."""
    hook_registry.emit(spec_name, **context)


__all__ = [
    "BUILTIN_SPECS",
    "ErrorPolicy",
    "HookError",
    "HookImplementation",
    "HookKind",
    "HookRegistrationError",
    "HookRegistry",
    "HookSpec",
    "UnknownHookError",
    "apply_filters",
    "emit",
    "hook_registry",
]
