# 0023 — Interface redesign around wiki conventions

- Status: Accepted
- Date: 2026-12-07

## Context

The first design system treated every page as a printed reference work: a narrow prose
column, a running head, a margin outline and almost no chrome. It was coherent for
reading a long article, but it left daily wiki work awkward:

- the page's actions were a row of text buttons, and there was no global way to start
  a new page;
- utility pages (edit, upload, recent changes, admin forms) used the same narrow,
  form-in-a-column layout, leaving most of a desktop viewport empty;
- the search field was small, there was no account menu, no theme override and no
  language switch for anonymous readers;
- the editor had no toolbar, preview or shortcut, and there was no unsaved-change
  guard;
- several strings were missing from the Chinese catalogue, and interface language was
  reachable only after signing in.

The visual language was distinctive, and replacing it with a generic CSS framework
would have traded one kind of mismatch for another. The problem was information
architecture and task layout, not the palette or type.

## Decision

Keep the serif reading surface and the sage palette. Rebuild the shell and utility
surfaces around conventions every wiki reader already knows.

1. **Shell.** A sticky header carries the global search, a filled "Create page" action,
   a theme button and an account menu. A grouped sidebar (Explore, Contribute, Mine,
   Tools) becomes a `<details>` drawer below 64rem. The footer carries site links and a
   language switch.
2. **Reading page.** The title is followed by a wiki-style tab row (Read, Edit, History)
   with Watch and a "More" menu (Properties, Move, Paragraph review, Page information).
   The prose measure is 72ch; the margin outline appears at ≥75rem.
3. **Utility pages.** Lists, forms, editors and metadata use one card vocabulary:
   card headers, bodies and footers; tables in a card with responsive labelled rows;
   filter bars in a toolbar card; statistics in a stat grid.
4. **Editing.** A two-column editor: the writing card (Markdown toolbar, Write/Preview
   modes, character count) and a publishing card (summary, minor, publish, revision).
   Preview calls the reading renderer through `POST /edit/{title}/preview`; a new
   `GET/POST /new/` prompt turns a title into an editor URL.
5. **Iconography.** A single inline SVG sprite (`webui/_icons.html`, `{% icon %}`)
   supports words; there is no icon font, CDN or build step.
6. **Theme.** The interface follows the system until the reader chooses light or dark
   with the header toggle; the choice is remembered in `localStorage`. This reverses
   the earlier "system only" rule because readers ask for a per-site override.
7. **Language.** The footer and the sign-in card post to Django's `set_language` with
   `next`, so anonymous readers can change the chrome language. The signed-in
   preference still wins. This reverses the earlier "no language switch" rule; the
   switch is in the footer, not the primary header, so it does not compete with search.
8. **Localization completeness.** Every `{% ui %}` string is present in
   `locale/zh_Hans/LC_MESSAGES/django.po`. `makemessages` is not run on this catalogue
   because it does not understand `{% ui %}`; the extractor and the catalogue are
   maintained together.

## Consequences

- The reading page keeps its editorial identity; the utility surfaces become legible
  workspaces rather than narrow forms.
- No frontend framework or build chain is introduced. CSS remains one layered file and
  JavaScript remains progressive enhancement.
- The interface needs a full Chinese catalogue after every copy change. The
  `extract_interface_messages --check` command catches a stale registry, and the
  localization test asserts a translated page.
- The footer language switch changes the session/cookie for anonymous readers. A
  signed-in reader's `UserPreferences.language` is copied into the session when the
  preference is saved or the account signs in.
- A theme choice is stored per browser, not per account. Clearing site data returns the
  interface to the system preference.

## Rejected alternatives

- **Adopt Pico, Bootstrap or DaisyUI.** Quicker, but the default look is exactly the
  templated appearance the redesign is trying to leave, and the existing cascade and
  print styles would need extensive overrides.
- **Adopt Tailwind and a build step.** Adds a Node toolchain and opaque class strings to
  server-rendered templates for no gain at this size.
- **Hide the language switch and rely on `Accept-Language`.** Fails a Chinese reader
  whose browser is configured in English, which is common on shared machines.
- **Keep the theme system-only.** Contradicts a reader who wants one site dark while
  the desktop stays light.
- **Put language and theme in the primary header.** Crowds the two controls every
  reader needs first: search and account.

## Follow-up

- A site-editable `MediaWiki:Sidebar` would replace the contents of
  `webui/_site_nav.html`; the shell and active-state logic stay.
- Plural `{% blocktranslate %}` coverage and per-message protection defaults remain
  follow-ups (ADR 0019).
