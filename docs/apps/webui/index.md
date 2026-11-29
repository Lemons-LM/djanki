# Web UI App

`apps.webui` will render wiki pages for browsers. Not implemented yet.

## Scope

- Canonical page view: `/wiki/{namespace_prefix}{display_title}`.
- Alias resolution with a 301 to the primary title; redirect pages 301 to the target
  (max 5 hops, semantics already implemented in
  `apps.core.services.titles.resolve_title`).
- Revision permalinks: `/r/{revid}` and `/r/p{page_id}-r{page_rev_number}`.
- Read paths use `apps.core.selectors` and the permission service; the app owns only
  presentation.

## Interfaces

- Consumes: `resolve_title`, `resolve_revision`, `page_history`, `parse_wikitext`
  (parser boundary), `permissions.can`.
- Renders through Django templates in `templates/`.

## Non-goals

- No domain writes in this app; edits go through the API or future form views that
  call the core services directly.
- No client-side framework; server-rendered HTML first.
