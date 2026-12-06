# Hooks v1

- **Status:** Stable
- **Version:** 1
- **Owner:** `common/hooks.py` (registry), `apps/extension` (plugin host)
- **Conformance:** `apps/extension/tests.py`

Hooks v1 is the in-process extension contract between the domain, the web UI and
plugins. It is deliberately not an HTTP contract and not a durable event bus:
handlers run synchronously in the caller's transaction or render path. Durable
cross-process delivery uses the outbox contract ([events-v1](events-v1.md)).

## Hook specification

A contract is a `HookSpec`:

| Field | Meaning |
| --- | --- |
| `name` | Stable dotted identifier, e.g. `page.edited` |
| `kind` | `action`, `filter` or `first` |
| `parameters` | Keyword names every action handler must accept |
| `error_policy` | `propagate` (default) or `isolate` |
| `description` | Human-readable purpose shown by `manage.py plugins --hooks` |

Applications may add specs at import time. The built-in action specs are
`operation`, `page.*`, `user.*`, `file.*` and `interface.message_saved`; the
built-in filters are `interface.text`, `render.html` and `search.query`.

## Call semantics

### Action

```python
hook_registry.emit("page.edited", event="page.edited", ...)
```

Handlers receive the declared keywords and return nothing. They run in ascending
priority order; equal priorities keep registration order. A handler that raises
propagates by default, which rolls back the surrounding domain transaction. An
`isolate` spec logs the failure and continues.

### Filter

```python
new_value = hook_registry.apply_filters(
    "interface.text", value, key="Edit", language="en", params={}
)
```

The first positional argument is the current value; handlers return a replacement
or `None` to leave the value unchanged. The final value is returned to the caller.

### First result

```python
answer = hook_registry.first_result("extension.lookup", **context)
```

Handlers return a value or `None`; the first non-`None` result wins and later
handlers are skipped.

## Registration rules

- A registration name is stable and unique per spec. Replacing it keeps its
  position among equal priorities.
- Registration validates the callable's signature against the spec's
  `parameters`; a handler must accept every keyword or declare `**kwargs`.
- Unknown spec names raise `UnknownHookError`.
- The registry is process-local and populated at startup. It is not persisted and
  not shared between workers.

## Plugin manifest

A plugin implements the manifest shape:

```python
class Plugin:
    name: str
    version: str
    description: str
    requires: tuple[str, ...]
    def setup(self, api: PluginAPI) -> None: ...
```

`PluginAPI.register(spec, callback, name=None, priority=0)` is the only required
registration surface; `PluginAPI.implementing(obj)` registers `@hookimpl`-marked
methods. `requires` is a list of plugin names and setup is topologically ordered.

## Loading paths

1. Django `AppConfig.ready()` calls the API directly.
2. `DJANKI_PLUGINS` lists `module:PluginClass` or `module:setup`.
3. Installed packages publish the `djanki.plugins` entry-point group.

`DJANKI_PLUGIN_DISABLED` skips by manifest name, `DJANKI_PLUGIN_ENTRY_POINTS`
toggles discovery and `DJANKI_PLUGIN_STRICT` (default on) makes import, ordering
or setup failures fatal.

## Compatibility

`apps.core.hooks.register_hook`, `dispatch_hook`, `registered_hooks`,
`unregister_hook` and `emit_operation` are version-1 compatibility APIs. They
delegate to the same registry with the `legacy` plugin label and default priority.

## Conformance

`apps/extension/tests.py` covers:

- priority ordering, replacement position and `@hookimpl` registration;
- dependency ordering, missing dependencies and strict setup failure;
- signature validation and isolated failures;
- filter `None` semantics, search-query rewriting and HTML post-processing;
- entry-point discovery, the `plugins` command and JSON diagnostics.

The generated interface message registry is checked separately by
`apps/interface/tests/test_messages.py` and `extract_interface_messages --check`.
