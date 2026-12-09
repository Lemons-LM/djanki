# 0025 — Template modules and category sort keys

- Status: Accepted
- Date: 2026-12-09

## Context

The template and category subsystems were usable but stopped short of the features
wiki editors expect:

- Template transclusion ignored `<noinclude>`, `<includeonly>` and `<onlyinclude>`,
  so template documentation leaked into every transcluding page.
- Parameter defaults could not reference another parameter.
- There was no `Module:` namespace and no `{{#invoke:}}`, so template logic had to be
  expressed entirely with parser functions.
- Common parser functions (`#ifexpr`, `#iferror`, `#titleparts`, `#time`) were missing.
- Categories had no sort keys. `properties.categories` was a flat list of titles, and
  listings ordered by binding id because the category display title is identical for
  every member.
- Hidden categories (`__HIDDENCAT__`) were not recognised.

The architecture keeps properties as the single write source for category membership
(ADR 0010/0022). Any design had to preserve that constraint and the revision-synced
projection.

## Decision

1. **Template include directives.** Transcluded template text is comment-stripped, then
   `<onlyinclude>` blocks win when present; otherwise `<noinclude>` blocks are removed
   and `<includeonly>` tags are unwrapped. The source revision is never modified.
2. **Nested parameter defaults.** Parameter substitution resolves defaults recursively,
   so `{{{1|{{{2|fallback}}}}}}` works.
3. **More parser functions.** `#ifexpr`, `#iferror`, `#titleparts`, `#time`,
   `DEFAULTSORT` and `DISPLAYTITLE` are supported. `#time` implements the common
   single-letter format codes and an hours-centric offset.
4. **Module namespace and Lua.** `Module` (828) and `Module talk` (829) are built-in
   namespaces with first-letter case. Module pages use the normal revision model and
   store Lua source in the `main` slot.
5. **`#invoke` runtime.** One `lupa` Lua runtime is created lazily per page expansion
   and reused by all modules on that page. Modules expose a documented subset of
   Scribunto: `frame.args`, `frame:getParent()`, `frame:getTitle()`,
   `frame:expandTemplate`, `frame:callParserFunction`, and `mw.text`, `mw.ustring`,
   `mw.title`, `mw.site`, `mw.log`. Module output is parsed as wikitext.
6. **Sandbox and limits.** `io`, `os`, `package`, `debug`, `require`, `do(load)file`,
   `load`, `loadstring`, `collectgarbage`, `coroutine` and `arg` are removed; memory is capped at
   64 MiB and a debug hook aborts modules after 5 million instructions. Any Lua or
   Python failure logs a warning and renders empty text.
7. **Optional dependency.** `lupa` is the `lua` extra and a dev dependency. Without it,
   `#invoke` renders empty text and `manage.py check` emits `template.W001`. This keeps
   the base install dependency-free and makes the degradation explicit.
8. **Module dependencies.** `TemplateBinding` also records `#invoke` targets, so
   `rebuild_template_bindings --check` covers modules and cascading protection reaches
   module pages.
9. **Category sort keys.** `properties.categories` accepts strings and
   `{title, sort_key}` objects. `properties.default_sort_key` is an optional page-level
   key. The effective key is explicit key → default key → member primary title.
   `CategoryBinding.sort_key` stores the effective key at sync time, so category
   listings can order in SQL; legacy rows fall back to their title binding in the
   selector.
10. **Hidden categories.** A category page whose current main slot contains
    `__HIDDENCAT__` is hidden: its membership is omitted from the member page footer,
    the category page shows a notice, and the property editor still exposes the row.
11. **API parity.** REST member/history rows expose `sort_key`; MediaWiki
    `prop=categories` rows include the effective `sortkey`.

## Consequences

- Template and category behaviour now matches the common MediaWiki editing model
  without adding a second category source of truth.
- Lua modules are trusted code. Only users who can edit the Module namespace can
  publish them; the sandbox bounds damage from bugs but is not a security boundary
  against a determined editor with module rights.
- The default install does not evaluate `#invoke`; deployments that want modules must
  install the `lua` extra. The check warning makes this visible.
- Sort keys are denormalized into bindings; a title change re-derives them through the
  normal revision/projection path. Legacy rows sort correctly through the selector
  fallback but should be rebuilt to refresh the stored keys.
- `mw.ustring` implements Unicode-aware case and length but pattern functions fall back
  to Lua's byte-oriented `string` library.

## Rejected alternatives

- **Implement Lua in Python.** A partial interpreter would be slower and less
  compatible than an embedded runtime, and would still need a sandbox.
- **Separate module content model / parser service.** Module source is small text and
  is read on the render path; a new content model and migration would add complexity
  without changing the contract.
- **Store sort keys only in properties and sort in Python.** Pagination and SQL
  ordering would become inconsistent and larger categories would load every row.
- **Drive category membership from wikitext links.** It would create a second write
  source and break the property editor and projection guarantees (ADR 0022).

## Follow-up work

- Scribunto's remaining library (`mw.html`, `mw.language`, full `mw.site.stats`) and a
  per-render CPU budget.
- Tracking categories for script errors and template loops.
- Marking hidden categories on `Special:Categories`.
