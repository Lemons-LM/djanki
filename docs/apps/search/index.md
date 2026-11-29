# Search App

`apps/search` will index page content and answer queries. Not implemented yet.

## Scope

- An index rebuilt from revisions: every live page's current `main` and `properties`
  slots feed the index (the projection pattern from
  [ADR 0011](../arch/decisions/0011-projection-registry-and-parser-boundary.md)).
- Index maintenance registers a synchronizer in `apps.core.projections` so new
  revisions are indexed in the same transaction.
- A query API under `/api/v1/search/` returning page hits with title and snippet.

## Interfaces

- Consumes: `get_revision_state` for content extraction, the projection registry for
  incremental updates, `rebuild_*`-style management command for full rebuilds.
- Storage backend decision (database FTS vs. external engine) is deferred to an ADR.

## Non-goals

- No ranking heuristics beyond the storage engine's relevance in v1.
- No search over suppressed or deleted pages for regular users; visibility follows
  `apps.core.permissions`.
- No MediaWiki `action=query&list=search` compatibility (belongs to the API adapter).
