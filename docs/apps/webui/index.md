# Web UI App

The browser routes include `/wiki/{title}` for reading and
`/wiki/{title}/edit` for editing the main slot. Read routes resolve titles through
`apps.core.services.titles.resolve_title`, permanently redirects aliases and redirect
pages to the canonical title, and render the main slot as escaped plain text. The edit
form calls `edit_page()` with the displayed revision ID and preserves drafts on edit
conflicts. Basic template transclusion is applied before rendering. Full wikitext
rendering and broader navigation are not implemented yet.

## Scope

- Revision permalinks: `/r/{revid}` and `/r/p{page_id}-r{page_rev_number}`.
- Read paths use `apps.core.selectors` and the permission service; the app owns only
  presentation.

## Interfaces

- Consumes: `resolve_title`, `get_revision_state`, and `permissions.can`.
- Renders through Django templates in `templates/`.

## Non-goals

- The app owns no domain write logic; edit submissions call the core service.
- No client-side framework; server-rendered HTML first.
