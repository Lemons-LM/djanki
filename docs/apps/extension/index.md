# Extension App

`apps/extension` is the plugin host. It builds on the language-neutral hook
contracts in `common/hooks.py`; the versioned contract is
[hooks-v1](../../contracts/hooks-v1.md) and the design is recorded in
[ADR 0020](../../arch/decisions/0020-typed-hooks-and-plugin-host.md).

## Hook contracts

A `HookSpec` declares a name, a kind, the keyword parameters handlers accept, an
error policy and a description. Three kinds exist:

- **action** — side effects; `hook_registry.emit(name, **context)` runs handlers
  in priority order, lowest first. Failures propagate by default so a hook inside
  a write transaction rolls the write back.
- **filter** — value transforms; `apply_filters(name, value, **context)` threads
  a value through handlers. Returning `None` means "leave it unchanged".
- **first** — the first non-`None` result wins.

Built-in action specs mirror the domain lifecycle: `page.created`, `page.edited`,
`page.moved`, `page.deleted`, `page.restored`, `page.protected`,
`page.patrolled`, `user.blocked`, `user.unblocked`, `user.rights_changed`,
`file.uploaded`, `file.moved`, `interface.message_saved` and the normalized
`operation` event. Built-in filters are `interface.text`, `render.html` and
`search.query`.

Registration validates the callable signature against the spec, so a missing
parameter fails at startup. Registration names are stable and replacing one keeps
its position among equal priorities; `AppConfig.ready()` may run more than once.

## Writing a plugin

```python
from apps.extension.plugins import Plugin, hookimpl


class AuditPlugin(Plugin):
    name = "acme.audit"
    version = "1.0.0"
    description = "Record edits in an external audit log."
    requires = ("acme.core",)

    def setup(self, api):
        api.register("page.edited", self.record, name="audit.edit", priority=50)

    @hookimpl("interface.text", priority=10)
    def decorate(self, value, **_):
        return value

    def record(self, **event):
        ...
```

`PluginAPI.register` labels implementations with the plugin name;
`api.implementing(self)` registers every `@hookimpl`-marked method.

## Loading

Three paths converge on one registry:

1. a Django app calls `api.register(...)` from its own `AppConfig.ready()`;
2. `DJANKI_PLUGINS` lists `module:PluginClass` or `module:setup` targets;
3. installed packages publish the `djanki.plugins` entry-point group.

Settings:

| Setting | Default | Meaning |
| --- | --- | --- |
| `DJANKI_PLUGINS` | empty | Comma-separated dotted targets loaded at startup |
| `DJANKI_PLUGIN_DISABLED` | empty | Manifest names to skip |
| `DJANKI_PLUGIN_ENTRY_POINTS` | on | Discover the `djanki.plugins` entry-point group |
| `DJANKI_PLUGIN_STRICT` | on | Fail startup when a plugin cannot be imported, ordered or set up |

`requires` names other plugins; setup order is topological and missing, disabled
or cyclic dependencies are errors.

## Introspection

```bash
uv run python manage.py plugins
uv run python manage.py plugins --hooks
uv run python manage.py plugins --json
uv run python manage.py plugins --check
```

`--check` exits non-zero when any plugin is disabled or failed.

## Compatibility

`apps.extension.hooks` re-exports the legacy API (`register_hook`,
`dispatch_hook`, `registered_hooks`, `unregister_hook`, `emit_operation`) from
`apps.core.hooks`. It delegates to the typed registry with the `legacy` plugin
label, so the existing `user.autoconfirm`, `user.watch` and
`special.operation_log` observers run unchanged. New code should use the plugin
API.

## Scope and non-goals

- Plugins are trusted deployment code. There is no sandbox, runtime installation
  or dynamic loading of user-supplied Python.
- Hooks are synchronous and in-process. Durable cross-process delivery remains
  the transactional outbox ([events-v1](../../contracts/events-v1.md)).
- Hooks do not change access control; permissions stay in
  `apps.core.permissions`.
