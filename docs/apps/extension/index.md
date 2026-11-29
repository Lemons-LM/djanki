# Extension App

`apps.extension` will provide the hook system for optional wiki extensions. Not
implemented yet.

## Scope

- Documented hook points aligned with existing seams: the projection registry
  (`apps.core.projections`), the parser boundary (`apps.core.services.parser`) and
  service-level pre/post hooks.
- A safe registration API: extensions declare hooks at startup via `AppConfig.ready`,
  never monkey-patch domain code. Registration is named and idempotent.

## Interfaces

- `register_hook(name, callable)` with a stable set of hook names documented here
  once implemented.
- Hooks run synchronously inside the caller's transaction unless documented
  otherwise; a raising hook fails the operation (matching projection semantics).

## Non-goals

- No dynamic code loading (no runtime-installed extensions without a deployment).
- No hook-based access-control changes; permissions stay in `apps.core.permissions`.
- No event bus / async queue in v1.
