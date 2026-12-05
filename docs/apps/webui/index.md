# Web UI App

The browser routes include `/` for the home page, `/wiki/{title}` for reading and
editing/history/watch actions under separate top-level prefixes (`/edit/{title}`,
`/history/{title}`, `/watch/{title}`) so a page title may itself be `edit/sth` or
`sth/edit` without colliding. For MediaWiki compatibility, `/wiki/{title}` also
accepts `?action=edit`, `?action=history` and `?action=watch`; both styles resolve
the same title and never conflict with a title containing `/edit`,
`/r/{revid-or-slug}`
for revision permalinks, `/recent-changes/` and `/search/`. Read routes resolve titles
through `apps.core.services.titles.resolve_title`, permanently redirect aliases and
redirect pages to the canonical title, and render the main slot through
`render_markdown_text()` for Markdown pages or `render_wikitext()` for wikitext
pages: headings, internal links, lists and emphasis are HTML, and all
other source text is escaped. The edit form calls `edit_page()` with the displayed revision ID, or `create_page()`
with `base_revid=0` for a missing title, and preserves drafts on edit conflicts. Template transclusion is applied
before rendering. Linked uploaded files render through an image map, including `thumb` figures,
`NNpx` widths and captions; broader navigation and non-numeric image sizing remain.

## Routes

| Route | View | Purpose |
| --- | --- | --- |
| `/` | `navigation.home_view` | Site home: masthead, search, main-page link, recent saves, browse links |
| `/login/` | `accounts.login_view` | Sign-in form; starts a session and honours a safe `next` |
| `/logout/` | `accounts.logout_view` | POST-only sign-out |
| `/register/` | `accounts.register_view` | Self-service account creation, gated by `SiteConfig.open_registration` |
| `/wiki/{title}` | `pages.page_view` | Read a page, canonicalize titles, `?oldid=` permalink, `?diff=` unified diff |
| `/wiki/File:{name}` | `pages.page_view` (`_file_view`) | File description page with metadata and download link |
| `/history/{title}` | `navigation.history_view` | Paginated revision history with permalinks |
| `/edit/{title}` | `pages.edit_view` | Edit the main slot; creates a new Markdown page when the title is missing |
| `/paragraphs/{title}` | `paragraphs.paragraphs_view` | Paragraph list, lock state and pending merge proposals |
| `/paragraphs/{title}/lock` | `paragraphs.paragraph_lock_view` | Claim or release a paragraph lock |
| `/paragraphs/{title}/edit` | `paragraphs.paragraph_edit_view` | Submit a paragraph modification or deletion |
| `/paragraphs/{title}/proposals/{id}/…` | `paragraphs.proposal_*` | Decide, apply or withdraw a merge proposal |
| `/r/{revid-or-slug}` | `navigation.revision_view` | Render one revision with metadata |
| `/recent-changes/` | `navigation.recent_changes_view` | Newest visible revisions across the wiki |
| `/search/` | `navigation.search_view` | Search form and paginated current-revision results |
| `/watchlist/` | `navigation.watchlist_view` | The signed-in user's watched pages |
| `/upload/` | `pages.upload_view` | Upload a file and open its description page |
| `/wiki/Category:{name}` | `navigation.category_view` | Category description and visible member pages |
| `/watch/{title}` | `pages.watch_view` | POST: add/remove the page from the watchlist |

Suppressed revisions are hidden from readers without `core.suppress_page`; deleted and
suppressed pages follow the same read-permission rules as the REST API.

## Scope

- Read paths use `apps.core.selectors` and the permission service; the app owns only
  presentation.
- History and recent-changes lists paginate at 50 rows; search returns at most 50
  hits with plain-text snippets.

## Presentation

All templates extend `webui/base.html` through
`{% extends base_template|default:"webui/base.html" %}`; the
`fragment_base` context processor substitutes `webui/_fragment.html` when a request
carries `X-Djanki-Fragment: 1`, which is how History API navigation fetches the content
region alone (ADR 0017).

- `static/webui/djanki.css` holds the design system: tokens, layout and components,
  organised in cascade layers (`reset`, `tokens`, `base`, `layout`, `components`,
  `utilities`) so no selector fights another.
- `static/webui/djanki.js` adds heading anchors and the margin outline, and upgrades
  same-origin link clicks into client-side transitions. Both features are optional.
- `static/webui/fonts/` self-hosts Literata and Schibsted Grotesk (OFL, latin and
  latin-ext woff2). CJK falls back to the platform's serif/sans stack.
- `seo.py` derives the meta description, canonical URL and `Article` JSON-LD from the
  rendered page; `context_processors.page_meta` supplies the canonical URL and language.
- `templatetags/webui_tags.py` provides `diff_rows`, which classifies unified-diff lines
  for the diff view.
- `base.html` exposes `{% block site_styles %}`, `{% block site_scripts %}` and
  `{% block head_extra %}` as the insertion points for site-level CSS/JS
  (`MediaWiki:Common.css`/`Common.js`, `MediaWiki:Gadget-*`), and navigation lives in
  `webui/_site_nav.html` so a `MediaWiki:Sidebar` equivalent can replace its contents
  without touching the layout.

The full design rationale — tokens, breakpoints, and why each component exists — is in
[design.md](design.md).

## Interfaces

- Consumes: `resolve_title`, `resolve_revision`, `get_revision_state`, `page_history`,
  `visible_pages`, `search_documents`, `search_snippet`, `render_wikitext`,
  `permissions.can`, `register_user` and `SiteConfig.get_solo`.
- Renders through Django templates under `apps/webui/templates/webui/`.

## Non-goals

- The app owns no domain write logic; edit submissions call the core service.
- No client-side framework; server-rendered HTML first.
