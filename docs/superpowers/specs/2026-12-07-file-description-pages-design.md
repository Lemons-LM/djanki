# File description pages, licenses and file categories — design

Date: 2026-12-07
Status: approved (2026-12-07)
Scope: `apps.file`, `apps.core` (move/title registry), `apps.webui`, `apps.special`,
`apps.api`, docs, ADR 0021

## Intent

Uploaded files must carry the same descriptive information as wiki pages:
a license, a short description, categories, and free-form text the uploader can
write on the file page. Today `File` is metadata-only and the File-namespace page
is synthesized from the `File` row, so there is nowhere to put a description,
a license, a revision history, or categories.

The user asked for: license and description fields on files, and the ability to
write something on the file page. Categories are the same feature: a file page
that is a real page joins with the existing category machinery for free.

## Current state (recon)

- `file.File` stores binary metadata (`storage_key`, `mime_type`, `size`, `sha1`,
  upload versions). It has no content, properties, revisions or category rows.
- `/wiki/File:X` is rendered by `apps/webui/views/pages.py::_file_view`, and only
  when `resolve_title()` raises `PageNotFound`. If a `Page` row in namespace 6
  exists, the generic page path renders it instead and never shows file facts.
- `/edit/File:X` already creates a normal `Page` in namespace 6 through
  `_missing_edit_view`; the edit form edits only the main slot, not properties.
- Page categories are `properties.categories` projected by
  `property.CategoryBinding`; category pages, `Special:UncategorizedPages`,
  MediaWiki `prop=categories` and the REST category endpoints all read it.
- `Special:*` listings are declarative: adding a `Listing` to the catalog creates
  `/special/<slug>/` automatically.
- `move_file()` changes only `File.title`; `move_page()` changes only the Page.
  Nothing currently keeps a file and a same-titled Page in sync.
- `delete_page()` soft-deletes a Page; there is no file delete service.

## Goals

- A File-namespace `Page` is the file's description page: main slot holds free
  text, `properties.categories` holds categories, `properties.file` holds
  `license`, `description`, `author` and `source`.
- Uploading a file can create the description page with those fields in the same
  transaction (web form and REST API).
- `/wiki/File:X` renders file facts, description metadata, rendered body and
  category links, with Edit/History/Watch working like any page.
- The existing category system is reused unchanged: category pages list file
  pages, `CategoryBinding` history covers them, `prop=categories` works for
  `File:` titles once a description page exists.
- `Special:UncategorizedFiles` lists active files whose description page has no
  active category (including files with no description page).
- Moving a file keeps its description page and title in sync in both directions.
- Ordinary editors can rename files and add file aliases, using the same
  page-move/edit permissions as any page. Aliases resolve for URLs and for
  `[[File:...]]` inclusion, and file-usage projections follow them.
- An idempotent backfill command creates description pages for existing files.
- Docs and an ADR; no new database migration for the binary metadata.
- Storage keeps opaque UUID keys and gains explicit serving-safety tests.

## Non-goals

- Deleting a file from the UI, or coupling `delete_page` to `File.is_deleted`.
  Deleting a description page leaves the binary downloadable (documented).
- File title swaps (`move_page(conflict_policy="swap")` stays rejected for
  namespace 6 in this round).
- Restructuring `File`/`FileRevision`; binary versions keep their current model.
- Fixing links to old file titles after a move (pre-existing limitation).
- Search ranking changes; description pages become searchable as ordinary pages.
- MediaWiki `Special:UploadWizard`, license templates or a license taxonomy.
- Content-addressed storage or cross-file blob deduplication; see Storage.

## Anti-goals

- A second content/revision model for file descriptions.
- Storing description or categories only on `File` with no revision history.
- Deriving file categories from the page body text at read time.

## Approaches considered

1. **Metadata fields on `File` + a `FileCategoryBinding` projection.** Smallest
   change, but free-form text has no revisions, edit UI, diffs, watch or search,
   and it duplicates the Page model. Rejected once free text and history were
   required.
2. **Generalize `CategoryBinding` to page-or-file members.** One projection table,
   but changes an existing model, its unique constraints, selectors and API for
   little gain once the description page is a Page. Rejected.
3. **Description page is a real File-namespace `Page`** (chosen). File keeps only
   binary metadata; all page machinery applies. Costs: the `/wiki/File:` route
   must merge facts with page content, and file/page moves must stay in sync.

## Design

### Data model

No schema change to `file.File`. A description page is an ordinary `core.Page`
with `namespace = 6` and primary title equal to `File.title`. Its properties are:

```json
{
  "schema": 1,
  "titles": {"primary": "Example.png", "aliases": []},
  "categories": ["Screenshots"],
  "file": {
    "description": "One-line summary",
    "license": "CC-BY-SA-4.0",
    "author": "Uploader name",
    "source": "https://example.org/source"
  },
  "infobox": {}
}
```

`apps.core.services.content.validate_properties` accepts an optional `file`
object whose present keys are strings (additive change; unknown subkeys are
preserved). Missing `file` or empty strings are valid.

Invariant: an active description page title and its `File.title` are equal
(within namespace 6 normalization), maintained by upload, move and backfill.

File aliases are the description page's `properties.titles.aliases`, so they use
the existing alias machinery: `/wiki/File:Alias` 301s to the primary title, and a
conflict check keeps aliases from stealing another page's title. File inclusion
and usage projections resolve an alias or redirect to the primary description
page, then to its `File` row, so `[[File:Alias]]` renders the same image as
`[[File:Primary]]` and counts toward the same usage.

Description-page lookup is: the active **primary** `TitleBinding` for the file
title, whose page is not a redirect and not deleted. A redirect or an alias at
that title is not a description page. When the title is occupied by one:

- an upload that supplies page fields fails with `TitleConflict`; an upload with
  no page fields succeeds and the file simply has no description page;
- `backfill_file_pages` skips the title and reports it;
- `move_file` renames only the `File` row and leaves the occupying page alone.

### Storage and serving safety

The storage key stays an opaque `uploads/<uuid4hex>` path: it contains no user
input and no extension, so a web server that accidentally serves the storage
root has no filename-derived handler to invoke. That, not hashing, is the RCE
defence. MediaWiki's hash-sharded `images/a/ab/Name.ext` layout exists for
deduplication and immutable versioning and is safe only because that directory is
configured not to execute scripts.

Content addressing (`uploads/<sha1>`) is rejected for this round: `FileRevision`
has a unique `storage_key`, so sharing blobs needs reference counting and a GC
before replaced versions can be deleted. `File.sha1` already supports duplicate
reporting without touching storage layout.

Additional hardening in this work:

- `SECURE_CONTENT_TYPE_NOSNIFF = True` is set explicitly in `base.py`/`prod.py`.
- Downloads keep `application/octet-stream` plus `Content-Disposition:
  attachment`; inline responses stay limited to the raster allowlist.
- A security regression test uploads HTML/SVG/PHP-named and HTML-content files
  and asserts they are never returned with an active content type.
- Docs state that `MEDIA_ROOT` must not be web-served by the production front
  end; downloads go through the API only.

### Upload

`upload_file()` gains optional `main`, `description`, `license`, `author_text`,
`source` and `categories` arguments:

- On a new file, or on a version upload whose title has no description page yet,
  after creating/reusing the `File` row in the same transaction, create the
  description page via `core.services.pages.create_page` with Markdown main
  content (empty by default) and the `file`/`categories` properties.
- If a description page already exists at that title, leave it untouched (the
  upload is a binary version change, not a metadata overwrite).
- Page creation needs `core.edit`. If the uploader lacks it and supplied any
  page-field value, fail with `PermissionDenied`; if they supplied none, upload
  succeeds without a description page (legacy behavior).
- `upload_file` lives in `apps.file` and may call core services; core must not
  import it.

Web `UploadFileForm` adds `license` (text input with a `<datalist>` of presets),
`description` (single-line), `author` and `source` (optional), and `categories`
(comma-separated). REST `FileUploadSerializer` gains the same optional fields;
`FileSerializer` output is unchanged except an additive `categories`,
`description`, `license` summary read from the current description page.

### Rendering

- `page_view` gains a File-namespace branch after `resolve_title` succeeds and
  before generic page rendering: render `webui/file.html` with file facts (or a
  "no file uploaded" notice when the Page has no `File`), the `file` infobox,
  the rendered main slot, category links and the usual Edit/History/Watch actions.
  Aliases and redirects keep the standard 301 canonicalization.
- `_file_view` (no description page) keeps rendering facts and gains a "Create
  description" edit link; it no longer needs to be the only File route.
- Description text goes through the existing template expansion and
  `render_markdown_text`/`render_wikitext` pipeline, so links, images and
  templates behave like on any page. The generated image map applies.

### Editing

- `EditPageForm` gains optional `description`, `license`, `author`, `source`,
  `categories` and `aliases` fields, rendered only when the edited page is in
  namespace 6. The aliases field edits `properties.titles.aliases` and needs only
  `core.edit_page`, which every signed-in group has.
- `edit_view` merges those fields into the current properties (preserving
  `titles`, `redirect`, `infobox` and unknown keys) and calls `edit_page` with
  main + properties in one revision. Existing title and category
  synchronization then runs as usual.
- Creating a description page for an existing file continues to work through
  `/edit/File:X` (`_missing_edit_view`); its form now exposes the same fields.
- License values are free strings; the UI offers presets
  (`CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, `Public domain`, `Proprietary`) via a
  datalist, so custom licenses remain possible without a migration or enum.

### Categories and special pages

- Category pages list File-namespace members automatically because they are
  Pages with `CategoryBinding` rows. The "Pages in this category" copy stays.
- Add `UNCATEGORIZED_FILES` to `apps/special/services/catalog/files.py`
  (`slug="uncategorized-files"`, title "Uncategorized files", section files).
  Source: active `File` rows whose normalized title has no namespace-6 Page with
  an active `CategoryBinding`. Files with no description page are included.
  Rows link to `/wiki/File:<title>`.
- `Special:UncategorizedPages` already filters namespace 0, so file pages do not
  pollute it.

### Moves and aliases

- Add a page-title-change callback to `apps.core.projections`
  (`register_page_title_handler` + `notify_page_title_changed`), mirroring
  `notify_category_titles_changed`. It is called from `sync_title_bindings` after
  a primary-title change, not only from `move_page`, so an ordinary property edit
  (web or REST) that changes the primary title also stays in sync. The file app
  registers a handler (`apps/file/projections.py::sync_file_title`) that renames
  the matching `File` row; a conflicting `File` title raises `TitleConflict` and
  rolls the revision back.
- Renaming follows page-move semantics: `core.move_page` + `core.edit_page`
  (every signed-in group already holds both). The file-specific `move_file`
  permission stops being a gate; it stays declared on `File.Meta.permissions` for
  compatibility, but `PERMISSION_MAP["move_file"]` and `MW_RIGHTS["movefile"]`
  map to `core.move_page`, and the docs mark it deprecated.
- `move_file()`:
  1. requires `core.move_page` + `core.edit_page`;
  2. rejects a title already used by an active `File`;
  3. if the file has an active, non-redirect description page, calls `move_page`
     with the page's current revision and `create_redirect=True`; the registered
     handler updates `File.title`;
  4. if there is no description page, updates `File.title` directly;
  5. emits `file.moved` in both cases.
- `move_page(conflict_policy="swap")` raises `InvalidTitle` for namespace 6.
- A direct `move_page` on a description page also updates `File.title` through
  the handler; if the file row is missing (a description page for a never-uploaded
  title) the handler no-ops.
- File aliases are ordinary page aliases: the edit form exposes them, URL
  resolution 301s, and a shared file-name resolver (`resolve_file_names()` in
  `apps.file`) resolves active title bindings—including aliases and
  redirects—to the primary `File`. `image_url_map()`, the file-usage projection
  and MediaWiki `prop=imageinfo` use it, so aliases render and count as usage.

### Delete and restore

Deleting a description page uses the existing `delete_page` (releases category
bindings, restores normally). The `File` row and download stay available; the
page falls back to the facts-only view. A soft-deleted description page counts as
absent for upload/backfill, which create a fresh page (new history) rather than
restoring it. Restoring after the file was renamed creates title drift; the
system does not auto-reconcile it, and `backfill_file_pages --check` reports it.

### Backfill

`manage.py backfill_file_pages [--user <username>] [--dry-run] [--check]`
creates a description page (empty Markdown main, standard properties) for every
active `File` without one, using the given actor (default: the earliest active
superuser; error when none exists). It is idempotent, not wired into migrations,
and `--check` performs no writes: it reports files without description pages and
File/Page title drift, exiting non-zero when anything is found.

### MediaWiki compatibility

- `prop=categories` works for `File:` titles once a description page exists.
  The `_query` File fast path merges page-derived props (`categories`, `info`,
  `revisions`/content when requested) with file props, so
  `prop=imageinfo|categories` includes both. A File title with no description
  page returns a MediaWiki-style `missing` entry for page props instead of a 404;
  `imageinfo`/`fileusage` keep their current file-only behaviour.
- `prop=imageinfo` resolves alias and redirect File titles through the shared
  file-name resolver before looking up the `File` row.
- `action=parse` and `prop=revisions` work on description pages automatically.
- `action=edit` remains restricted to wikitext pages, so Markdown description
  pages are not editable through the adapter (same as any Markdown page).
- `list=allimages`, downloads and the file-usage shape are unchanged.

## Testing

- Upload with license/description/categories creates a description page with
  those properties; empty upload still works; an uploader without `edit` who
  supplies page fields gets a permission error.
- `/wiki/File:X` renders facts, license/description rows, body and category links;
  a Page without a File renders the "no file" notice; a File without a Page keeps
  the facts-only view with a create link.
- Editing a file page updates main + properties in one revision; history shows
  it; an unchanged main with property-only changes still creates a revision.
- A category page lists a categorized file page; `Special:UncategorizedFiles`
  includes uncategorized files (with and without description pages) and excludes
  categorized ones.
- An ordinary signed-in user (no special grants) can rename a file page and add
  an alias; the alias URL 301s, `[[File:Alias]]` renders through
  `image_url_map()`, and file-usage rows attribute to the primary title.
- `move_file` renames the Page, leaves a redirect, and updates `File.title`;
  `move_page` on a File page updates `File.title`; a property edit that changes
  the primary title also updates `File.title`; a conflicting file title makes the
  write fail; swap is rejected.
- `backfill_file_pages` creates missing pages, is idempotent, `--dry-run` writes
  nothing, and `--check` reports File/Page title drift with a non-zero exit.
- Deleting a description page leaves the file downloadable and the facts view
  reachable.
- Storage safety: HTML/SVG/PHP-named files and HTML-content files are served
  only as `application/octet-stream` attachments (or inline raster allowlist
  when genuinely a raster type), never with an executable/active content type,
  and `X-Content-Type-Options: nosniff` is present.

## Documentation

- ADR 0021 (file description pages and the File/Page title invariant).
- `docs/apps/file/index.md`, `docs/apps/webui/index.md`,
  `docs/apps/special/index.md`, `docs/apps/api/index.md`, `docs/routes/index.md`.
- Document the storage layout and serving rules (`MEDIA_ROOT` not web-served,
  opaque extensionless keys, attachment/allowlist responses) and the deprecated
  `file.move_file` permission.
- Remove the file-categories item from `docs/todo.md` and note it in
  `docs/arch/mw-feature-survey.md`.
- Regenerate `apps/interface/contracts/messages.json` for new `{% ui %}` keys.

## Risks

- Route change: a Page in namespace 6 that exists today renders as a normal page;
  after this change it renders as a file description page. That is the intended
  behavior, but any accidental namespace-6 pages will change appearance.
- Description pages inherit page protection and paragraph-lock machinery. This is
  acceptable; binary uploads remain governed by file permissions.
- File/page title drift is now a correctness invariant; the title-change handler
  and the DB unique constraints are the backstops, and
  `backfill_file_pages --check` reports drift operationally.
- The permission model changes on purpose: renaming a file now follows page-move
  semantics, so ordinary editors can rename files and aliases. `file.move_file`
  is deprecated but stays declared to avoid an unnecessary permission-row
  migration; no seeded group ever had it, so no user loses an ability.

## Decisions left to the builder

- Exact copy and layout of the file infobox and the "no file uploaded" notice.
- How `resolve_file_names()` batches alias/redirect resolution (one binding query
  for the normalized keys plus one for their primary bindings) and whether it
  reuses the per-render parse cache.
- Command flag spelling and output format for `backfill_file_pages`.
- License preset list contents beyond the five named above.
