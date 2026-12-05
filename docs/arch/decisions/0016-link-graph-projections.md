# ADR 0016: Link-graph projections and special pages

Status: Accepted (2026-12-05)

## Context

Djanki had no projection of which pages link to which titles. `TitleBinding`,
`CategoryBinding`, `FileUsageBinding` and `TemplateBinding` each cover one
relationship, and the parser used to extract `[[...]]` targets only for wikitext.
Consequently the MediaWiki special pages that depend on a link graph — lonely
pages, wanted pages/categories/templates/files, what-links-here, most-linked pages
and related changes — could only be answered by scanning every current revision at
request time, which contradicts the read-path rule.

Markdown is the native content language (ADR 0015), so link extraction had to work
for Markdown pages too without moving parsing logic out of the replaceable parser
component (ADR 0014).

## Decision

- Add two rebuildable projections written by `core` inside the revision
  transaction:
  - `LinkBinding` (`source_page`, `kind` = `link`/`transclusion`, target
    `namespace` + `normalized_title`, release history);
  - `ExternalLinkBinding` (`source_page`, absolute `http(s)` URL, release
    history).
- Do not store a target page FK. Resolution always joins active `TitleBinding`
  rows, so a page created, moved or deleted later needs no projection rewrite.
- Canonicalize targets in the sync service, not in parser facts: strip fragments,
  strip one leading `:` (which forces the main namespace), map the `Image:` alias
  to `File`, then `normalize_title` with `MAIN` for links and `TEMPLATE` for
  transclusions.
- Register the sync through `apps.core.projections`, alongside file usage and
  templates; release rows on delete, resync on restore, and expose
  `rebuild_link_bindings [--check]` plus a special-page action.
- Add the `markdown-parser` v1 contract (`POST /internal/v1/parse-markdown`) with
  `link_targets`, `template_targets` and absolute `external_links`; implement it
  in the Python engine and the Rust service. Add `external_links` to parse-v1
  additively.
- Keep `Page.redirect_target` authoritative for redirect reports and synchronize
  it with `properties.redirect` in both `create_page` and `edit_page`.
- Render the special-page suite from a declarative `Listing` registry with one
  generic view, shared visibility filtering and an optional `required_action`.
  Link-derived listings never scan page text.

## Consequences

- Link reports are cheap and consistent with the revision transaction.
- Every revision now parses its main slot for links/transclusions/external links
  in addition to the existing file-usage and template projections. A shared parse
  cache is a follow-up, not a correctness issue.
- Unresolved references resolve implicitly when a page is later created, because
  resolution is a join rather than stored state. A rebuild is only needed after
  historical drift.
- Block-list data is restricted to `user.block_user`; other listings use the same
  deleted/suppressed filters as `visible_pages`.
- External links are absolute `http(s)` only; relative links, fragments, images and
  `mailto:` are not indexed. URLs over 2,048 characters or UTF-8 bytes are skipped so
  SQLite and PostgreSQL behave identically and the btree index stays valid.
- The migration creates empty projections. Existing wikis must run
  `manage.py rebuild_link_bindings` once after deploying this change; new and edited
  revisions populate the projections automatically.

## Rejected alternatives

- **Scan current revisions per request.** No schema change, but O(pages) parsing on
  every view and impossible to paginate cheaply.
- **Store a resolved `target_page` FK.** Stale after creation, moves and deletes;
  every title lifecycle event would need a re-resolution pass.
- **Extract Markdown links in a Python-only helper.** Breaks the engine-neutral
  parser contract; the Rust service must return the same facts.
- **Keep the block list public.** Block reasons, issuers and IPs are restricted
  data; `user.block_user` is the existing right that governs them.
- **One bespoke view per special page.** ~40 pages would duplicate pagination,
  visibility and permission logic.

## Follow-up work

- Share one parse per revision across the file-usage, template and link syncs.
- File categories and `未分类的文件`, which need a file-category model.
- Global/central pages, OAuth registration, 2FA, gadgets, TimedText, Lint,
  cross-wiki data and Scribunto remain explicit non-goals.
