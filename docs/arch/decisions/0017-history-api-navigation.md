# ADR 0017: History API navigation over server-rendered pages

Status: Accepted (2026-12-05)

## Context

The web UI is server-rendered Django templates: one URL, one document, one render.
Readers asked for single-page navigation — clicks that replace the content region
without a full document load, with `pushState`/`popstate` keeping the address bar and
the back button honest.

The naive way to deliver that is a client-side application: Django returns a shell and
JSON, the browser renders everything. That would discard three things the project
already depends on: crawlers and link previews read the HTML; readers without
JavaScript read the HTML; the existing test suite asserts on the HTML. ADR 0014 also
treats the render path as a contract (`render-v1`), and a JSON shell would push
presentation across a boundary the project deliberately kept on the server.

There is a second, smaller requirement: a site must eventually be able to customise
its own CSS, JS and navigation (the MediaWiki `MediaWiki:Common.css`,
`MediaWiki:Gadget-*.css/js` and `MediaWiki:Sidebar` equivalents). Whatever mechanism
is chosen has to leave room for those assets without re-architecting the shell.

## Decision

Keep one set of templates and one rendering path. Add a request mode, not a second
application.

- **Fragment request mode.** A request carrying `X-Djanki-Fragment: 1` renders the same
  page template with `webui/_fragment.html` as its base instead of `webui/base.html`.
  The base template is chosen by `apps.webui.context_processors.fragment_base`, so page
  templates extend `base_template|default:"webui/base.html"` and fill the same blocks
  either way. There is no second view, no fragment route and no parallel serializer.
- **Progressive enhancement.** `djanki.js` intercepts eligible same-origin GET link
  clicks only. It fetches the target URL in fragment mode, validates that the response
  is same-origin and HTML, swaps `#content`, updates `document.title`, pushes the
  final URL (after any redirect), moves focus, and announces the new title. `popstate`
  replays the fetch without pushing. Any failure falls back to a normal navigation.
- **Forms stay ordinary.** POST submissions cause a full load. The result is a
  redirect to a document, and a redirect is the browser's job.
- **The shell owns the extension seams.** `base.html` exposes `{% block site_styles %}`,
  `{% block site_scripts %}` and `{% block head_extra %}` for site- and gadget-level
  assets, and navigation is one partial (`webui/_site_nav.html`) rendered into both the
  desktop sidebar and the header menu. A site-editable sidebar replaces the partial's
  contents; the grid, breakpoints and `aria-current` handling stay.

## Consequences

- Readers get client-side navigation; crawlers, no-JS readers and the test suite keep
  the full document they already understood.
- The template layer stays single: one page template serves both modes, so a UI change
  cannot land in one mode and miss the other.
- Fragment responses cost the same server work as full ones, minus layout. Caching, if
  added later, can treat them as the same resource with a `Vary: X-Djanki-Fragment`
  header.
- The client must handle: redirects (push the final URL), non-HTML and cross-origin
  responses (fall back), in-page anchors (leave to the browser), and focus/announcement
  for accessibility. These are covered in `apps/webui/static/webui/djanki.js`.
- A future site-asset or gadget feature has a declared insertion point instead of
  requiring a shell rewrite.

## Rejected alternatives

- **Client-rendered SPA over a JSON API.** Breaks crawlers, no-JS readers and the
  server-rendered test suite; duplicates presentation between Python and JavaScript.
- **A second set of "partial" routes.** Duplicates the route table and the templates;
  the fragment header keeps one URL serving both shapes.
- **Turbo/htmx-style full-body replacement.** Encourages per-fragment endpoints and
  makes the accessible focus behaviour harder to reason about than an explicit swap.
- **No single-page navigation.** It was the requirement; this ADR records how it was met
  without giving up the server render.

## Follow-up work

- `Vary: X-Djanki-Fragment` and cache headers when a CDN is introduced.
- Gadget registry and `MediaWiki` namespace rendering for `Common.css`/`Common.js`.
- Site-editable sidebar contents from a `MediaWiki:Sidebar`-equivalent page.
