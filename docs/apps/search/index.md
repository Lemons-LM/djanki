# Search App

`apps.search` maintains a rebuildable `SearchDocument` for each page's current
revision. `SearchConfig.ready()` registers synchronization in the core projection
registry; title, main text and serialized properties are indexed transactionally.
The initial backend is portable database `icontains` matching with title-first
metadata and plain-text excerpts, not an external search engine or FTS ranking.

## Interfaces

- `GET /api/v1/search/?q=...` returns paginated page ids, titles, revision ids and
  snippets. Search requires `core.read` and omits deleted/suppressed pages from
  results; indexed rows are retained for rebuild consistency.
- Run `uv run python manage.py rebuild_search_index` to reconstruct the index, or
  pass `--check` to report drift without writing.
- Search uses current revisions only; historical content and file metadata are not
  included.

## Contract and conformance

The versioned, engine-neutral contract is [search-v1](../../contracts/search-v1.md).
Its canonical corpus and query cases are `apps/search/contracts/search-v1.json`;
the Python adapter is `apps.search.conformance` and the reference backend is
`apps.search.backends.DatabaseSearchBackend`. The tests run the suite against the
database backend, an independent in-memory backend and a deliberately broken
backend, so the suite cannot pass vacuously. Result ordering is not part of v1:
switching from update-time order to relevance ranking does not change the contract.

## Component boundary and target language

[ADR 0014](../../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
makes search a replaceable component. The in-process `SearchDocument`
projection is the first implementation. The production target splits it in two:

- An indexer that consumes `revision.created` / `revision.deleted` events from the
  transactional outbox and maintains the index. It is a Rust service and the first
  engine is tantivy; the event contract does not name the engine.
- A query service behind `GET /internal/v1/search` returning the same result shape as
  the current API: page ids, titles, revision ids and snippets.

The query contract is engine-neutral, so tantivy can be replaced by OpenSearch or
another engine without changing callers. The indexer must be idempotent by event
`id` and support a full rebuild.

## Limitations

Database substring matching is the first-release backend; large installations
should evaluate a dedicated full-text index before scaling. Ranking prefers title
matches, then orders each tier by most recent page update. Result order is not part
of the search-v1 contract, so a later relevance engine can change it.
