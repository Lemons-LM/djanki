# ADR 0021: File description pages

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** ADR 0005 (permission ownership), ADR 0010 (category bindings),
  ADR 0011 (projection registry)

## Context

`file.File` stored only binary metadata. The File-namespace page was synthesized
from that row, so files had no free-form description, license, categories,
aliases or revision history. Editing `/wiki/File:X` could create an unrelated
`Page` that the renderer then shadowed, and nothing kept the two titles aligned.

The product needs file pages that behave like wiki pages: a license and short
description, a body the uploader can write, categories, aliases and a history.

## Decision

### A File-namespace `Page` is the description page

`file.File` remains binary metadata (`storage_key`, `mime_type`, `size`, `sha1`,
upload versions). A same-titled `core.Page` in namespace 6 holds the description:

- main slot: Markdown free text;
- `properties.file`: `{description, license, author, source}` (string values);
- `properties.categories`: the existing category property;
- `properties.titles.aliases`: file aliases.

Upload can create the page in the same transaction; `/wiki/File:X` renders file
facts plus the page body, infobox and categories. A file with no page keeps the
facts-only view, and a page with no file renders a "no file uploaded" notice.

### One title invariant, enforced by a projection callback

Description page titles and `File.title` are equal within namespace-6
normalization. `core.projections` now exposes `register_page_title_handler` and
`notify_page_title_changed`; `sync_title_bindings` calls them whenever a primary
title changes, so ordinary property edits (web or REST) and `move_page` all keep
the `File` row in sync. A conflicting file title raises `TitleConflict` and rolls
back the revision. File-namespace title swaps are rejected.

### Renaming follows page-move semantics

Renaming a file requires `core.move_page` + `core.edit_page`, not the file-specific
`file.move_file`, so ordinary editors can rename files and aliases like any page.
`file.move_file` remains declared for compatibility but is no longer checked;
`PERMISSION_MAP`/`MW_RIGHTS` map `movefile` to `core.move_page`. `move_file()`
calls `move_page()` when a description page exists and updates only the `File` row
otherwise.

### Categories are the existing projection

Because the description page is a `Page`, `CategoryBinding` synchronizes it inside
the revision transaction: membership is transactional, history-preserving and
renamed atomically with category moves. No second category model exists.

### Storage and serving

Storage keys remain opaque `uploads/<uuid4hex>` paths with no user input or
extension. Downloads are `application/octet-stream` attachments; inline responses
are limited to raster image types; `SECURE_CONTENT_TYPE_NOSNIFF` is explicit.
`MEDIA_ROOT` must not be web-served in production.

## Consequences

- File pages gain history, diffs, watch, search, aliases and permissions for free.
- `Special:UncategorizedFiles` is a namespace-6 query over `CategoryBinding`.
- `backfill_file_pages [--dry-run|--check]` creates missing pages and reports
  title drift.
- File usage and image rendering resolve aliases and redirects to the primary
  file; `rebuild_file_usage` reconciles rows after bulk renames.
- Deleting a description page does not delete the binary; the file falls back to
  the facts-only view. File deletion remains a separate future feature.
- Existing file-usage rows are not rewritten inside a rename transaction; a
  rebuild is the documented repair for bulk renames.

## Rejected alternatives

- Metadata fields on `File` only: no revision history, edit UI, diffs or search.
- Generalizing `CategoryBinding` to page-or-file members: changes an existing
  model and API for no gain once the description page is a `Page`.

## Follow-up

- File deletion and restore coupled to the description page.
- File title swaps and namespace moves.
- A structured license taxonomy (the string value is deliberately open).
