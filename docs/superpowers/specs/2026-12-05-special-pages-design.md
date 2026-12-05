# Special pages and link-graph projections — design

Date: 2026-12-05
Status: implemented (2026-12-05)
Scope: `apps.special`, `apps.core` (link projections), `apps.parser`,
`apps.webui`, docs/contracts, ADR 0016

## Intent

`apps.special` currently owns only the operation log (`GET /api/v1/operations/`).
`docs/apps/special/index.md` promises management listings, maintenance entry points
and a block-list UI; none exist. This work closes that gap and also implements the
MediaWiki special pages that Djanki's data model can support without new
subsystems.

The user asked for three phases in one pass:

1. the original four maintenance pages plus the maintenance command entry points;
2. the data-backed special pages (protected pages, redirects, unused files/templates/
   categories, short/long pages, most-*, file reports, user/admin reports, system
   info);
3. the link-dependent pages (lonely pages, wanted pages/categories/files/templates,
   what-links-here, most-linked pages, related changes, external-link search).

## Goals

- A browser special-page suite under `/special/` with honest data for every listing.
- A rebuildable link graph (`LinkBinding`) and external-link projection
  (`ExternalLinkBinding`) so link-dependent pages never scan page text at read time.
- Maintenance actions (`rebuild_title_bindings`, `rebuild_category_bindings`,
  `rebuild_link_bindings`, `rebuild_file_usage`, `rebuild_template_bindings`,
  `gc_content`) callable from the web UI with permissions, CSRF and audit logging.
- Contract and documentation updates so parser/search parity rules keep holding.

## Non-goals

- Global/central auth, global blocks/groups/accounts, OAuth client registration,
  2FA, gadgets, TimedText, Lint, cross-wiki data, Wikidata, upload wizard,
  disambiguation/tracking categories, mass message, edit recovery, Scribunto/Lua.
- File categories and `未分类的文件`: `File` is not a `Page` and has no category
  model; adding one is a separate feature.
- `孤立媒体文件页`: file description pages are synthesized from `File` rows, not
  `Page` rows; `unused-files` is the equivalent report.
- REST endpoints for the new listings. The browser pages are the deliverable; the
  existing operation-log REST endpoint is unchanged.
- MediaWiki `Special:` URL aliases. Native routes stay `/special/<slug>/`.

## Constraints

- All writes go through services inside `transaction.atomic()`; listings are
  read-only and add no write path.
- One writing component per table: link projections are written by `core` inside
  `create_revision`, like the existing file-usage and template projections.
- Projections are rebuildable and keep release history; rows are never deleted.
- SQLite and PostgreSQL must behave identically; no SQL-side title normalization.
- Repo rules: docstring on every function, docs under `docs/`, ruff/black at 100,
  `mypy apps config`, pytest coverage gate 85%.
- Dirty edits must not break: existing projections parse the same revision three
  times (file usage, templates, links). Accepted for now; a shared parse cache is a
  follow-up.

## Approaches considered

1. **Link data for lonely/wanted pages.**
   - Add a `LinkBinding` projection (chosen). Consistent with `TitleBinding`,
     `CategoryBinding`, `FileUsageBinding`, `TemplateBinding`; cheap reads; needs a
     migration, a sync, a rebuild command and a parser fact for Markdown.
   - Scan current revisions per request. No schema change, but O(pages) parsing on
     every view and contrary to the repo's read-path rule.
   - Defer lonely/wanted pages. Rejected by the user.

2. **Listing implementation.**
   - A declarative listing registry plus one generic view/template (chosen). ~40
     pages share pagination, permissions, visibility and rendering.
   - One view and template per page. Repetitive and easy to drift.

3. **Markdown link facts.**
   - Extend the parser boundary with a Markdown fact operation and a versioned
     contract (chosen). Keeps engines swappable (Python + Rust).
   - Python-only regex outside the boundary. Cheaper, but breaks the component
     contract.

4. **Maintenance execution.**
   - In-process service calls from the view (chosen). The existing `gc_content`
     command logic moves into a service so CLI and web share one path.
   - Shelling out to `manage.py`. Adds a process boundary, harder to test and to
     report results.

## Design

### 1. Parser facts

`apps/core/services/parser.py`:

- Add `external_links: list[str]` to `ParsedWikitext` (additive parse-v1 field).
- Add `ParsedMarkdown` with `link_targets: list[str]`,
  `template_targets: list[str]` and `external_links: list[str]`.
- Add `parse_markdown(text) -> ParsedMarkdown` to the `WikitextParser` protocol
  and the module boundary (`parse_markdown_facts`).
- Markdown wiki links use the same `[[target|label]]` grammar as the renderer;
  Markdown transclusions use the same `{{...}}` grammar as the template
  preprocessor.
- `external_links` means absolute `http`/`https` URLs only: inline
  `[label](https://…)` links and autolinks `<https://…>` on the Markdown side,
  `[https://… label]` on the wikitext side. Images, relative links, fragments,
  `mailto:` and other schemes are excluded. Both implementations return the same
  document-order, deduplicated list; this rule is pinned by the new contract
  fixtures.

`apps/parser/engine.py`: the regex engine implements `parse_markdown` using the
existing wikilink regex plus markdown-it inline tokens; the wikitext parser also
returns `external_links`.

`apps/parser/remote.py`: `parse_markdown` calls `POST /internal/v1/parse-markdown`.

`services/parser` (Rust): expose `external_links` in `/internal/v1/parse`; add
`/internal/v1/parse-markdown` returning the markdown facts using pulldown-cmark
events. New fixtures and conformance tests.

Contracts:

- `docs/contracts/parse-v1.md`: document `external_links` (additive).
- New `docs/contracts/parse-markdown-v1.md`, contract name `markdown-parser`,
  version 1: request `{"markdown": "..."}`, response
  `{"link_targets": [...], "template_targets": [...],
  "external_links": [...]}`.
- Checked-in fixtures under `apps/parser/contracts/`; conformance suite extended
  with a markdown parser check.

### 2. Link projections

New models in `apps/core/models/link_binding.py`:

`LinkBinding`

| Field | Type | Notes |
| --- | --- | --- |
| `source_page` | FK `Page` (`PROTECT`, `related_name="link_bindings"`) | Page containing the reference. |
| `kind` | `CharField(16)` + check constraint | `link` for `[[...]]`, `transclusion` for `{{...}}`. |
| `namespace` | `PositiveSmallIntegerField` | Target namespace, normalized. |
| `display_title` | `CharField(255)` | Target as written (namespace prefix stripped). |
| `normalized_title` | `CharField(255)` | Normalization key from `apps.core.titles`. |
| `created_revision` | FK `Revision` (`PROTECT`) | Revision that introduced the link. |
| `released_revision` | FK `Revision` (`PROTECT`, null) | Revision that removed it. |
| `created_at` / `released_at` | datetime | `released_at IS NULL` = active. |

Constraints: unique active `(source_page, kind, namespace, normalized_title)`;
indexes `(kind, namespace, normalized_title, released_at)` and
`(source_page, released_at)`.

`ExternalLinkBinding`

| Field | Type | Notes |
| --- | --- | --- |
| `source_page` | FK `Page` (`PROTECT`, `related_name="external_link_bindings"`) | |
| `url` | `CharField(2048)` | Absolute URL, deduplicated per page. |
| `created_revision` / `released_revision` / timestamps | same pattern | |

Constraints: unique active `(source_page, url)`; index `(url, released_at)`.

Both models are written by `apps/core/services/links.py`:

- `sync_link_bindings(page, revision, properties)`: read the main slot, dispatch on
  `content_model`, extract `link_targets`/`template_targets` and `external_links`,
  canonicalize and normalize each target, deduplicate, release removed rows (never
  delete), create new rows. Registered through
  `apps.core.projections.register_projection_sync` in `CoreConfig.ready()`.
- `rebuild_link_bindings(check_only=False)` returns a report dataclass
  (`pages_scanned`, `released`, `created`, `drift`); `--check` reports the number of
  differing rows.
- `_release_active_projections` in `pages.py` also releases link and external-link
  bindings on delete; `restore_page` already calls `sync_projections`, which
  re-creates them.

**Target canonicalization** happens in `sync_link_bindings`, not in parser facts
(parse-v1 stays unchanged apart from the additive `external_links` field):

1. Trim whitespace; strip a `#fragment` suffix; drop a target that is empty after
   stripping (a pure section link is not a page reference).
2. Note a leading `:` and remove it; it forces the main namespace after namespace
   parsing (`[[:Category:Foo]]` references the category page, and `{{:Foo}}`
   transcludes a main-namespace page).
3. Map the `Image:` alias to the configured `File` namespace name before
   normalization (`[[Image:Foo]]` is a file reference).
4. Normalize with `normalize_title(raw, MAIN)` for `kind=link` and
   `normalize_title(raw, TEMPLATE)` for `kind=transclusion`, except that a leading
   colon forces `MAIN`. Skip invalid titles. Store the normalized
   `namespace`/`normalized_title` and a `display_title` without the fragment or
   leading colon.

No `target_page` FK: resolution is always joined against active `TitleBinding`
rows. This avoids stale targets when titles are created, moved or deleted.

**Redirect state fix.** `Page.redirect_target` is currently written only by
`create_page` from `properties.redirect`; `edit_page` can change the same property
without updating the FK, so redirect listings would be wrong for edited pages.
This work adds a shared `_apply_redirect_target(page, properties)` helper used by
both `create_page` and `edit_page` inside the write transaction: validate the
target exists and is not the page itself, set the FK, or clear it when the property
is removed. `create_page` keeps its current behavior; `edit_page` gains the same
synchronization. No migration or backfill is needed (the property and FK are
already consistent for pages created so far); a test covers add, retarget and
remove through `edit_page`.

### 3. Listing framework

`apps/special/services/listings.py`:

- `Column(key, label, kind)` with kinds `text`, `number`, `datetime`, `page`,
  `user`, `title`, `revision`, `file`, `url`.
- `Listing(slug, title, description, section, columns, source, row, params,
  empty_message)` where `source(request, params)` returns a `QuerySet` or a plain
  `Sequence` (grouped/Python-side results) and `row(obj) -> list[dict]` produces
  pre-formatted cells (`{"text", "url"}`).
- `LISTINGS: dict[str, Listing]` and `listing_sections()` for the index.
- `get_listing(slug)`, `resolve_params(listing, request.query_params)`.
- All listing queries filter according to the caller: `is_deleted`/`is_suppressed`
  and `can_view_deleted`/`can_review_suppressed`, matching `visible_pages`.

Five pages do not fit the tabular listing contract and get bespoke views and
templates: `category-tree` (nested tree), `page-info` (multi-section summary),
`statistics`, `version` and `namespaces`. `random` is a redirect view, not a
listing. Everything else, including grouped reports (`media-statistics`,
`duplicate-files`) and Python-side set differences (`unused-files`), uses the
generic registry with a `Sequence` result.

`apps/webui/views/special.py`:

- `special_index_view`: `GET /special/` lists sections and pages.
- `special_listing_view`: `GET /special/<slug>/` looks up the registry, checks
  `can(user, "read")`, paginates at 50, renders `webui/special/list.html`.
- `special_maintenance_view`: `GET /special/maintenance/` lists actions.
- `special_action_view`: `POST /special/maintenance/<action>/`; requires
  `can(user, "import")`; `mode=check|run`; `gc-content` additionally requires
  `confirm=yes` for `run`; renders `webui/special/action.html` with the report and
  emits a `maintenance.*` operation log entry on `run`.
- `special_random_view`: `GET /special/random/` redirects to a random visible page.

Routes in `apps/webui/urls.py`:

```
special/                         index
special/maintenance/             actions index
special/maintenance/<slug:action>/   POST
special/random/                  redirect
special/<slug:listing>/          generic listing
```

Ordering matters: the maintenance and random routes precede the generic slug
route.

Templates under `apps/webui/templates/webui/special/`: `base.html`, `index.html`,
`list.html`, `action.html`. `base.html` carries the shared nav and page frame;
existing templates are left untouched.

### 4. Catalogue

Sections: Maintenance, Pages, Files, Links, Users and admin.

| Route (`/special/…`) | Lists | Source |
| --- | --- | --- |
| `new-pages/` | Newest live pages | `Page.created_at` |
| `broken-redirects/` | Live redirects whose target is deleted or has no active title binding | `Page.redirect_target`, `TitleBinding` |
| `double-redirects/` | Redirects whose target is itself a redirect | `Page.redirect_target` join |
| `redirects/` | All live redirects with target | `Page.redirect_target` |
| `lonely-pages/` | Main-namespace live pages with no active inbound link | `LinkBinding` |
| `lonely-talk-pages/` | Talk-namespace live pages with no active inbound link | `LinkBinding`, built-in talk namespaces |
| `protected-pages/` | Pages with active protection (action, level, expiry) | `PageProtection` |
| `protected-titles/` | Active primary titles on protected pages | `TitleBinding`, `PageProtection` |
| `page-info/?title=` | One page's id, namespace, revision count, size, protection, categories, templates, files, link counts | selectors + projections |
| `all-pages/?prefix=&namespace=` | Active primary titles, alphabetical | `TitleBinding` |
| `short-pages/` | Live pages ordered by main-slot size ascending | `RevisionSlot` → `Content.size` |
| `long-pages/` | Same, descending | same |
| `most-revisions/` | Pages by `revision_count` | `Page` |
| `most-categories/` | Pages by active category count | `CategoryBinding` |
| `uncategorized-pages/` | Live main-namespace pages without an active category | `CategoryBinding` |
| `unused-categories/` | Live category pages with no members | `TitleBinding`, `CategoryBinding` |
| `categories/` | Category pages with member counts | `CategoryBinding` |
| `category-tree/` | Category pages nested under their parent categories, depth ≤ 5 | `CategoryBinding` |
| `files/` | Active files | `File` |
| `new-files/` | Newest files | `File.created_at` |
| `unused-files/` | Active files with no active use | `FileUsageBinding` |
| `duplicate-files/` | Files sharing a SHA-1 | `File.sha1` |
| `media-statistics/` | Count and bytes per MIME type | `File` |
| `mime-search/?mime=` | Files by MIME substring | `File.mime_type` |
| `most-linked-files/` | Files by active use count | `FileUsageBinding` |
| `unused-templates/` | Live template pages never transcluded | `TemplateBinding` |
| `most-transclusions/` | Template pages by active transclusion count | `TemplateBinding` |
| `wanted-pages/` | Unresolved main-namespace link targets, by count | `LinkBinding` (`kind=link`, namespace 0) ∖ `TitleBinding` |
| `wanted-categories/` | Category memberships whose category page does not exist | `CategoryBinding` keys ∖ `TitleBinding` (namespace 14) |
| `wanted-files/` | File links whose file record does not exist | `FileUsageBinding` keys ∖ active `File` titles |
| `wanted-templates/` | Unresolved transclusion targets | `LinkBinding` (`kind=transclusion`, namespace 10) ∖ `TitleBinding` |
| `what-links-here/?title=` | Active links to one title | `LinkBinding` (`kind=link`) |
| `most-linked-pages/` | Resolved titles by inbound link count | `LinkBinding` (`kind=link`) join `TitleBinding` |
| `related-changes/?title=` | Revisions in the last 30 days to pages linked from one page | `LinkBinding`, `Revision` |
| `external-link-search/?q=` | Active external links by URL substring | `ExternalLinkBinding` |
| `blocks/?target=&autoblock=` | Active user/IP/range blocks | `Block` |
| `active-users/?days=30` | Users with revisions in the window, by edit count | `Revision` |
| `user-contributions/?user=` | A user's revisions, newest first | `Revision` |
| `users/` | Accounts and their groups | `WikiUser` |
| `groups/` | Groups and permission counts | `Group`, `Permission` |
| `log/` | Operation log with target/event/time filters | `OperationLog` |
| `statistics/` | Page, revision, file, user and block counts | models |
| `version/` | Django/Python versions and app version | runtime settings |
| `namespaces/` | Configured namespace registry | `apps.core.namespaces` |
| `maintenance/` | Rebuild and GC actions | service calls |

Listing details that are easy to get wrong:

- **Broken redirects**: target deleted (`redirect_target__is_deleted=True`), target
  without an active `TitleBinding`, or self-redirect. Suppressed targets are shown
  only to callers with `can_view_deleted`.
- **Lonely pages**: live page whose active primary title key has no active inbound
  `LinkBinding` from a live source page. Self-links do not count as inbound.
- **Wanted pages**: group active `LinkBinding` rows with `kind=link` by
  `(namespace, normalized_title)` and exclude keys with any active `TitleBinding`.
  Counts are link occurrences across distinct source pages. `what-links-here`,
  `most-linked-pages`, `lonely-pages` and `related-changes` also use
  `kind=link`; transclusions are not inbound page links.
- **Wanted categories**: Djanki category membership is the `properties.categories`
  list, projected into `CategoryBinding`; text `[[Category:…]]` links render but do
  not grant membership. The report is therefore active `CategoryBinding` keys
  without an active category-namespace `TitleBinding`, not a `LinkBinding` query.
- **Wanted files**: `FileUsageBinding` is keyed by normalized title and records
  every parsed file link, resolved or not; compare its active keys against active
  `File` titles in Python (file counts are small and title normalization is
  Python-side by repo rule).
- **Wanted templates**: `TemplateBinding` cannot store unresolved transclusions
  (its `template_page` FK is required), so the new `kind=transclusion` rows in
  `LinkBinding` are the source; exclude keys with an active `TitleBinding` in the
  template namespace.
- **Unused files**: compare the active file set with the active-used key set the
  same way as wanted files, inverted.
- **Category tree**: rows come from `CategoryBinding` where the *source page* is in
  the category namespace; build child→parent edges and render bounded nesting.
- **Related changes**: load the source page's active outgoing links, resolve them
  through `TitleBinding`, then fetch revisions since the cutoff; exclude deleted
  and suppressed pages per caller rights.
- **Page info**: resolve the title with the existing `resolve_title`; all sections
  come from projections, no text scan.

### 5. Maintenance actions

`apps/special/services/maintenance.py`:

- `MAINTENANCE_ACTIONS: dict[str, MaintenanceAction]` with `slug`, `label`,
  `description`, `supports_check`, `requires_confirm`, `run(check_only)`.
- Actions: `rebuild-title-bindings`, `rebuild-category-bindings`,
  `rebuild-link-bindings`, `rebuild-file-usage`, `rebuild-template-bindings`,
  `gc-content`.
- `gc_content` logic moves out of `apps/core/management/commands/gc_content.py`
  into `apps/core/services/content.py` (or a new `gc.py`) returning a report
  dataclass; the command becomes a thin wrapper. Same for any rebuild helper that
  lacks a callable service (all current commands already call services).
- Views call the service in-process; `mode=check` passes `check_only=True`;
  `mode=run` writes.
- Auditing uses `apps.special.services.operations.record_operation` directly (the
  special app owns `OperationLog`; no new hook name is needed and `emit_operation`
  would reject an unregistered event). Event names stay within the existing
  32-character field and carry the slug in `details`: `maintenance.title_bindings`,
  `maintenance.category_bindings`, `maintenance.link_bindings`,
  `maintenance.file_usage`, `maintenance.template_bindings`,
  `maintenance.gc_content`. `target_type="maintenance"`, `target_id=None`,
  `target_title` is the action label, and `details` holds the report counts.
- Permission: `core.import_data` (sysop). Listing pages need `core.read`.
  `gc-content` additionally needs `confirm=yes` on `run`.

### 6. Visibility and security

- Listings call `can(user, "read")` once and filter deleted/suppressed rows using
  `can_view_deleted` / `can_review_suppressed`, mirroring `visible_pages`.
- Player-provided params (`prefix`, `title`, `user`, `mime`, `days`, `q`) are
  validated and length-limited; unknown values yield an empty list, not an error.
- Actions are POST-only, CSRF-protected, permission-checked, and audited. GET on an
  action route returns 405.
- The special index is readable by anyone with `core.read`.

### 7. Tests

- `apps/core/tests/test_link_bindings.py`: wikitext and Markdown link/transclusion
  extraction, fragment/leading-colon/`Image:` canonicalization, deduplication,
  release on edit/delete, restore, rebuild `--check` drift, external links,
  `edit_page` redirect target add/retarget/remove.
- `apps/parser/tests.py`: wikitext `external_links`; Markdown facts; conformance
  for `parse-markdown-v1`.
- `services/parser`: new Rust conformance tests and endpoint tests.
- `apps/special/tests.py`: registry smoke test (every listing returns 200 for a
  reader), targeted correctness tests for broken redirects, lonely pages, wanted
  pages, unused files/templates/categories, blocks, page info, and every
  maintenance action (permission denied, GET 405, check vs run, GC confirm,
  operation log).
- `apps/webui/tests.py`: special index links, pagination, visibility of suppressed
  content, CSRF on actions.
- Update `tests/test_performance.py` only if a listing warrants a query budget;
  never to hide an N+1.

### 8. Documentation

- `docs/apps/special/index.md`: replace the follow-up section with the implemented
  catalogue, routes, permissions and actions.
- `docs/routes/index.md`: add `/special/` routes.
- `docs/apps/core/index.md`: `LinkBinding`, `ExternalLinkBinding`,
  `rebuild_link_bindings`, delete/restore behavior.
- `docs/apps/parser/index.md` and `docs/contracts/`: external links, Markdown facts,
  new contract.
- `docs/todo.md`: remove the special-page follow-ups; keep soft IP blocks,
  protection notifications and the paragraph-editor web UI; add file categories,
  global/central pages and other excluded items to non-goals.
- `CLAUDE.md`: app map (`special`), projection list, commands, gotchas.
- ADR `0016-link-graph-projections.md`: link graph as a rebuildable projection,
  normalization-by-key resolution, external links as a sibling projection.

## Resolved after the builder review

- Wanted templates come from `LinkBinding(kind=transclusion)`; wanted categories
  from `CategoryBinding`; wanted files from `FileUsageBinding` compared against
  `File`. A single link-only source would silently produce wrong reports.
- Redirect listings are only as correct as `Page.redirect_target`, so the revision
  write path is fixed to keep it in sync with `properties.redirect`.
- Target canonicalization (fragment, leading colon, `Image:` alias) lives in the
  link sync service, keeping parse-v1 stable apart from additive fields.
- Maintenance audit records short events directly through `record_operation`;
  no hook registration or `OperationLog` field change is needed.
- The listing registry accepts `QuerySet` or `Sequence`; five non-tabular pages
  are bespoke views.
- External links are absolute `http`/`https` only, excluding images, relative
  links, fragments and `mailto:`.

## Sequencing

1. Parser facts + contracts (Python, Rust, conformance, docs).
2. Link projections + migration + sync/release/restore + rebuild command + ADR.
3. Listing framework + routes + templates + Phase 1 pages + maintenance actions.
4. Remaining Phase 2 pages.
5. Link-dependent Phase 3 pages + external-link search.
6. Docs sweep, full test/lint/type pass, fresh-DB check, commit and push.

## Left to the builder

- Column choices, labels and template styling.
- Page size (default 50) and query shapes that stay within the existing
  performance budgets.
- Whether to share one parse per revision across projections now or later.
- Exact wording of headings and empty states.
