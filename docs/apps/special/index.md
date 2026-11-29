# Special App

`apps.special` will host wiki management pages (MediaWiki "Special pages"). Not
implemented yet.

## Scope

- Queryable operation log: moves, deletes, restores, protection changes, blocks and
  uploads filtered by target and time. Protection already has `ProtectionLog`; this
  app exposes the unified read model and the remaining event types when they gain
  logs.
- Management listings: recent pages, broken redirects, orphaned pages, block list.
- Maintenance entry points that call existing commands (`rebuild_title_bindings`,
  `rebuild_category_bindings`, `gc_content`) behind permissions.

## Interfaces

- Consumes: core/user/property selectors and log models; no new domain state.
- All views require the permission service's checks; anonymous access follows
  `SiteConfig.anonymous_read`.

## Non-goals

- No new write paths — special pages orchestrate existing services.
- No user preferences or account management (belongs to the user app).
