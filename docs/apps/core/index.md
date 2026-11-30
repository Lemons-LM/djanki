# Core App

`apps/core` owns pages, revisions, content slots, title bindings, redirects, site
configuration and the write services. See the [project architecture](../../arch/project.md)
and [ADR index](../../arch/decisions/index.md).

## Models

| Model | Purpose |
| --- | --- |
| `Content` | Immutable canonical content, deduplicated by `(content_model, sha1)` |
| `Revision` | One edit; global `id` is the revid, `(page, page_rev_number)` unique |
| `RevisionSlot` | Named content role in a revision: `main` or `properties` |
| `Page` | Namespace, current revision, revision counter, redirect target, flags |
| `PageProtection` | Current structured protection per page/action with expiry |
| `ProtectionLog` | Append-only protection level change history |
| `TitleBinding` | Rebuildable title projection with release history |
| `SiteConfig` | Singleton for site name, anonymous read, site-level permissions |

A revision always has exactly two slots. Unchanged slots reuse the previous `Content`
row, so a property edit does not duplicate text and a text edit does not duplicate the
properties JSON.

## Services

| Module | Public functions |
| --- | --- |
| `services/content.py` | `canonicalize`, `get_or_create_content`, `validate_properties`, `default_properties` |
| `services/revisions.py` | `create_revision`, `get_revision_state`, `resolve_revision`, `edit_conflict` |
| `services/pages.py` | `create_page`, `edit_page`, `delete_page`, `restore_page`, `suppress_revision` |
| `services/protection.py` | `protect_page` (re-exported from `services.pages` for compatibility) |
| `services/titles.py` | `sync_title_bindings`, `resolve_title`, `rebuild_title_bindings` |
| `services/moves.py` | `move_page` (rename, redirect, swap) |
| `services/parser.py` | `parse_wikitext`, `WikitextParser` protocol — the parser boundary |
| `projections.py` | `register_projection_sync`, `sync_projections` — projection registry |
| `hooks.py` | `register_hook`, `dispatch_hook`, `emit_operation` — synchronous event hooks |

Every public service is atomic and permission-checked. `base_revid` is mandatory for
edits, moves, deletes, restores and protection changes; a stale value raises the same
`edit_conflict` payload shape everywhere (built by `edit_conflict()`).
Successful core write commands return `WriteResult[T]`; expected failures continue to
raise typed domain exceptions, and callers unwrap the command value explicitly.
Revisions always contain `main` and `properties` slots, and may also include named
additional slots with any non-empty content-model identifier. Unchanged additional
slots are carried forward automatically; writes can create or replace them through
the REST `additional_slots` map.

`create_revision()` calls the projection registry (`projections.py`) so titles and all
registered projections (categories today, search later) are derived from the same
properties object in one transaction. See
[ADR 0011](../arch/decisions/0011-projection-registry-and-parser-boundary.md).
Deleting a page releases both title and category bindings; restoring re-synchronizes
them and fails with `TitleConflict` if a title was taken.
Lifecycle hooks run synchronously inside the domain transaction; a hook failure
rolls back the write. `apps.special` subscribes to the normalized `operation` event
to persist the unified operation log.

## Structured protection

`PageProtection` has one row per `(page, action)`, a nullable `expires_at`, and a
`cascade` flag. Cascading protections propagate through the template app's
`TemplateBinding` projection, including nested transclusions (bounded to ten hops).
`Page.protection_level(action)` returns the active level or `open`.
`ProtectionLog` records every level/expiry change with actor, reason and current
revision. `services/protection.py::protect_page()` validates actions and levels,
requires `core.protect_page`, and updates rows + logs atomically. There is no
free-form `Page.protection` JSON field anymore. Which group each level requires is
data (`permissions.LEVEL_REQUIREMENTS`), not an inline branch.

## Titles and URLs

`properties.titles` is the source of truth:

```json
{"schema": 1, "titles": {"primary": "Main Page", "aliases": ["Home"]}}
```

- The primary title drives the canonical URL and heading.
- An alias resolves to the page; the web layer should 301 to the primary title.
- A redirect page is a regular `Page` with `redirect_target`; its title is bound
  normally.
- Removing or changing a title releases the binding; it is never deleted. Query
  `TitleBinding` for the complete history.
- Title normalization is Python-side: NFC, underscores/spaces, whitespace collapse,
  the namespace's first-letter or case-sensitive rule, and a `casefold()` uniqueness
  key limited to 255 characters and 255 UTF-8 bytes. The byte limit is checked
  independently of the character limit.

### Namespace registry

Built-in namespaces can be extended or overridden in settings with
`DJANKI_NAMESPACES`, keyed by non-negative namespace ID. Each entry must define a
unique `name` and a `case` rule (`first-letter` or `case-sensitive`); even namespace
IDs are paired with the next odd ID as their talk namespace when both are registered.
For example:

```python
DJANKI_NAMESPACES = {
    100: {"name": "Module", "case": "first-letter"},
    101: {"name": "Module talk", "case": "case-sensitive"},
}
```

The registry feeds title-prefix parsing, case normalization, namespace validation and
`GET /api/v1/namespaces/`.

## Revision identity

- `Revision.id` — global revid, MediaWiki-compatible.
- `Revision.slug` — `p{page_id}-r{page_rev_number}` for readable permalinks.
- `Revision.parse_slug()` parses the slug; lookups verify both fields.

## Management commands

- `rebuild_title_bindings [--check]` — rebuild the title projection from current
  revisions.
- `gc_content [--check] [--batch-size N]` — delete `Content` rows that no revision
  slot references and report reclaimed bytes. Referenced rows are never touched
  (`RevisionSlot.content` is `on_delete=PROTECT`).

## Tests

```bash
uv run pytest apps/core/tests -q
```

Tests cover slot invariants, content deduplication, stale `base_revid` rollback,
titles/aliases and release history, moves/redirects/swaps, delete/restore, structured
protection and expiry, blocked editors, and rebuild idempotency.
