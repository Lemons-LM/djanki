# ADR 0011: Projection registry and parser boundary

Status: Accepted (2026-11-29)

## Context

`core` owns the revision write path. Two cross-app concerns attach to every new
revision:

1. Projection apps need to reconcile projections from the `properties` slot.
   `property.CategoryBinding` does this today, and future projections (search index,
   link tables) will follow.
2. Wikitext parsing needs one engine, but `core` must not depend on the parser's
   implementation.

Before this ADR, `create_revision()` and `restore_page()` imported
`apps.property.services.categories.sync_category_bindings` **inline inside function
bodies** to dodge a circular import. That inverted the dependency direction: the
domain core depended on a downstream projection app, and the coupling was invisible at
module level. `apps/core/services/parser.py` was an empty placeholder with no
boundary at all.

## Decision

- **Projection registry** (`apps/core/projections.py`): projection apps register a
  synchronizer by name at startup (`AppConfig.ready()`). The registry exposes
  `sync_projections(page, revision, properties)`, which `create_revision()` and
  `restore_page()` call instead of importing projection apps. Registration replaces
  by name, so re-running `ready()` (test overrides) is safe. A failing synchronizer
  rolls the revision back.
- **Parser boundary** (`apps/core/services/parser.py`): core defines the
  `WikitextParser` protocol and the `ParsedWikitext` result (redirect target, link
  targets). `apps.parser` implements `RegexWikitextParser` (redirect directive
  including `#重定向`, `[[link]]` extraction) and registers it at startup. Consumers
  call `parse_wikitext()`; without a registered parser it raises
  `parser_not_configured` (500).

## Consequences

- `core` no longer imports `apps.property` anywhere; new projections (search, link
  table) need zero changes inside `core` services.
- The same seam is ready for richer parsers; the engine is swappable behind one
  protocol.
- Registration happens at import/startup time, so tests that clear the registry
  must restore it (none currently do; the registry is append-only in practice).
- `parse_wikitext()` raises until `apps.parser` (or another parser app) is installed;
  core never parses wikitext itself.

## Rejected alternatives

- **Django signals** (`post_save` on Revision): signals hide the write path, run
  outside the service's transaction discipline and cannot fail the revision
  atomically. The repo convention already states signals must not write domain state.
- **Direct import with `apps` app-registry indirection**: still couples core to
  specific app module paths.
- **Moving category sync into core**: would put property-domain logic in the wrong
  app.

## Follow-up work

- Search index projection registers here when `apps/search` is implemented.
- Richer `ParsedWikitext` fields (templates, transclusion, categories in wikitext)
  extend the dataclass without changing the call sites.
