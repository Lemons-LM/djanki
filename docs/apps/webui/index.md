# Web UI App

The initial browser route is `/wiki/{title}`. It resolves titles through
`apps.core.services.titles.resolve_title`, permanently redirects aliases and redirect
pages to the canonical title, and renders the main slot as escaped plain text.
Wikitext rendering, editing controls, and navigation are not implemented yet.

## Scope

- Revision permalinks: `/r/{revid}` and `/r/p{page_id}-r{page_rev_number}`.
- Read paths use `apps.core.selectors` and the permission service; the app owns only
  presentation.

## Interfaces

- Consumes: `resolve_title`, `get_revision_state`, and `permissions.can`.
- Renders through Django templates in `templates/`.

## Non-goals

- No domain writes in this app; edits go through the API or future form views that
  call the core services directly.
- No client-side framework; server-rendered HTML first.
