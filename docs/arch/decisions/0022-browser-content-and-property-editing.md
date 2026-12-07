# 0022 — Separate browser editors for content and properties

- Status: Accepted
- Date: 2026-12-07

## Context

The browser editor originally changed only the `main` slot. A first attempt to expose
properties put aliases, categories and the infobox into that same form as comma-
separated text and a raw JSON textarea. That is not how people edit a wiki: categories
are added and removed one at a time, an infobox is a set of key/value rows, and mixing
prose with metadata makes both harder to see. It also wrote properties and content in
one submission even when the editor only wanted to change one of them.

The properties slot remains the source of truth for titles, aliases, categories and the
infobox. Writing `CategoryBinding` rows directly from a browser action would create a
second write path and lose the revision history that makes the projection rebuildable.

## Decision

1. Content and properties have separate browser editors:
   - `/edit/{title}` edits only the `main` slot, with an edit summary and minor flag.
   - `/properties/{title}` edits aliases, categories and infobox entries; File pages
     also expose license, description, author and source there.
2. Both editors call `edit_page()` with `base_revid`. A property-only save is still an
   ordinary revision with an author, summary, minor flag, history entry and semantic
   diff (ADR 0001).
3. Categories, aliases and infobox entries are repeated rows:
   - each existing value is one editable row with a **Remove** checkbox;
   - blank rows are how new values are added, and an **Add** button appends another
     row with progressive enhancement;
   - the infobox is a pair of key and value inputs per row, never a JSON textarea.
4. Category membership is never changed through `CategoryBinding` directly. The
   property editor updates `properties.categories`; the registered projection
   synchronizer releases and creates bindings inside the revision transaction
   (ADR 0010/0011).
5. The property editor preserves unknown top-level property keys and prefills every
   row from the current revision.
6. Every page view renders its own categories as links (parent categories on a
   Category page). Category pages separate subcategories from ordinary member pages.
7. `/move/{title}` exposes `move_page()` in the browser, including category rename
   handling, with an optional redirect at the old title. The REST move endpoint remains
   the programmatic surface.
8. `GET /api/v1/categories/` lists categories that have active members, with counts,
   so the API can enumerate the projection without walking every category page.

## Consequences

- Content edits and property edits share one conflict model and one revision path;
  there is no "metadata update" that bypasses history.
- Editors see exactly what they are changing: prose in one place, structured metadata
  in another.
- Category membership, page categories and the category tree stay consistent because
  they read the same revision-synchronized projection.
- The property editor is row-based, so adding and removing one category, alias or
  infobox entry never requires remembering a comma or JSON syntax.

## Rejected alternatives

- One combined content-and-properties form: conflates two different editing tasks and
  makes property-only saves look like content edits.
- Comma-separated category and alias fields: error-prone, cannot express removal
  clearly, and hides one value per line.
- A raw JSON infobox textarea: exposes the storage format and invites syntax errors.
- Direct "add to category" buttons that write `CategoryBinding` rows: two write paths,
  no revision, and a projection that can drift from `properties.categories`.

## Follow-up

- Browser delete/restore and protection forms remain API-only.
- Bulk category editing (HotCat-style) is not part of this decision.
- Wikitext `[[Category:...]]` links still do not populate the structured categories
  property; that compatibility bridge needs its own decision.
