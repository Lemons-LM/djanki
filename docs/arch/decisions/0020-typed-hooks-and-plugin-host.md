# ADR 0020: Typed hook contracts and a plugin host

- **Status:** Accepted
- **Date:** 2026-12-06
- **Supersedes:** the string-only registry described in `docs/apps/extension/index.md`
  before this change (the old API remains as a compatibility layer)

## Context

The first extension mechanism was a global dictionary from hook name to
`callable(**kwargs)`. It was enough for in-tree observers but had no declared
contract, no ordering, no value transforms and no way to install an
out-of-tree plugin. Every implementation received an untyped keyword grab-bag; a
typo in a hook name or parameter was discovered at runtime, if at all.

A MediaWiki-style `$wgHooks` copy would repeat those problems. Django signals
are also a poor fit: they are global, string-named, unordered and side-effect
only, and a receiver cannot change a value.

## Decision

The versioned contract itself is documented in
[hooks-v1](../../contracts/hooks-v1.md).

### Contracts live in `common/hooks.py`

The registry is language-neutral and imports no `apps.*` module. A
`HookSpec` declares:

- `name` and `kind` (`action`, `filter`, `first`);
- the keyword parameters handlers must accept;
- `error_policy` (`propagate` by default, `isolate` for observers);
- a description used by `manage.py plugins --hooks`.

Registration validates the callable's signature against the spec, so a missing
parameter fails at startup instead of inside a transaction.

### Actions, filters and first-result hooks

- `emit(name, **context)` runs action handlers in priority order. A failure
  propagates, preserving the existing guarantee that a hook inside a write
  transaction rolls the write back.
- `apply_filters(name, value, **context)` threads a value through handlers;
  each returns a replacement or `None` to leave it unchanged.
- `first_result(name, **context)` stops at the first non-`None` answer.

Priorities are integers, lowest first. Equal priorities keep registration
order, and replacing a registration keeps its original slot, so repeated
`AppConfig.ready()` calls are deterministic. `isolate` logs and continues.

### Plugins are manifests, not loose callables

A plugin subclasses `apps.extension.plugins.Plugin`:

```python
class AuditPlugin(Plugin):
    name = "acme.audit"
    version = "1.0.0"
    requires = ("acme.core",)

    def setup(self, api):
        api.register("page.edited", self.record, name="audit.edit", priority=50)

    @hookimpl("interface.text", priority=10)
    def decorate(self, value, **_):
        return value
```

`PluginAPI.register` names implementations after the plugin by default.
`api.implementing(self)` registers `@hookimpl`-marked methods. `requires` names
other plugins; setup is topologically ordered and missing, disabled or cyclic
dependencies fail startup (`DJANKI_PLUGIN_STRICT`, on by default).

### Three loading paths, one registry

- Django apps call the API from `AppConfig.ready()`.
- `DJANKI_PLUGINS` lists `module:PluginClass` or `module:setup` targets.
- Installed packages publish the `djanki.plugins` entry-point group
  (`DJANKI_PLUGIN_ENTRY_POINTS`, on by default).

`DJANKI_PLUGIN_DISABLED` skips a plugin by manifest name.
`manage.py plugins [--json] [--hooks] [--check]` is the introspection surface;
`--check` fails when a plugin is disabled or failed.

### Built-in filters

The first real filter points are:

- `interface.text` — resolved interface text, after gettext/override;
- `render.html` — rendered article HTML, after parse/render;
- `search.query` — a user's query before the backend runs it.

This proves the filter path without inventing a second event bus. These filters
run synchronously; a failure propagates.

### Compatibility

`apps.core.hooks.register_hook`, `dispatch_hook`, `registered_hooks`,
`unregister_hook` and `emit_operation` remain, delegating to the typed registry
with the `legacy` plugin label. Existing in-tree observers (`user.autoconfirm`,
`user.watch`, `special.operation_log`) needed no change.

## Consequences

- Hook mistakes fail at startup; ordering is explicit; values can be
  transformed, not only observed.
- Plugins are ordinary Python deployment code. There is no sandbox and no
  runtime installation of untrusted code.
- The registry is process-local. Durable cross-process notification remains the
  transactional outbox's job; hooks are not a message queue.
- A plugin can register a handler for any declared spec, and applications may
  add their own specs at import time.
- Existing code keeps working; new code has a clear, typed surface.

## Rejected alternatives

- **Django signals.** Unordered, side-effect only, no value threading and no
  contract validation.
- **A `pluggy` dependency.** The required subset is small; vendoring a second
  plugin framework would add a dependency and a second vocabulary for the same
  concepts.
- **Async event bus in v1.** The core writes are transactional and synchronous;
  the outbox already covers durable delivery. An in-process bus would add
  failure modes without a consumer.
- **Dynamic loading of user-supplied code.** Trusting arbitrary uploaded Python
  is a security boundary this project does not take on.

## Follow-up work

- An example out-of-tree plugin package and an entry-point integration test.
- Per-implementation isolation overrides for opt-in observers.
- A read-only hook/plugin diagnostics endpoint for interface administrators.
