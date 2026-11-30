# Extension App

`apps.extension.hooks` exposes the synchronous registration API backed by
`apps.core.hooks`. Register handlers during app startup; a repeated registration
with the same name replaces the prior handler. Hook exceptions propagate so callers
inside a domain transaction roll back rather than silently losing side effects.

## Scope

- Supported event hooks are `page.created`, `page.edited`, `page.moved`,
  `page.deleted`, `page.restored`, `page.protected`, `user.blocked`,
  `user.unblocked`, `file.uploaded`, and `file.moved`; `operation` receives the
  corresponding normalized event payload.
- Extensions declare handlers at startup via `AppConfig.ready`; runtime code does
  not monkey-patch domain services.

## Interfaces

- `register_hook(hook_name, registration_name, callable)` with an explicit stable
  set of allowed hook points.
- Hooks run synchronously inside the caller's transaction unless documented
  otherwise; a raising hook fails the operation (matching projection semantics).

## Non-goals

- No dynamic code loading (no runtime-installed extensions without a deployment).
- No hook-based access-control changes; permissions stay in `apps.core.permissions`.
- No event bus / async queue in v1.
