# 0022 — Browser editing of content and properties

- Status: Accepted
- Date: 2026-12-07

## Context

The browser editor originally changed only the `main` slot. Properties — titles,
aliases, categories and the infobox — were reachable through the REST edit endpoint but
not through the normal edit form, so ordinary editors could not categorize a page or
add an alias without an API client. Category membership was also visible only on File
pages and on the category page itself; other pages never showed the categories they
belonged to. Category pages could be renamed only through the API, even though a
category rename has to revise every member page through the category-rename handler.

The properties slot is the source of truth for categories and titles. Writing category
bindings directly from a browser action would create a second write path and lose the
revision history that makes the projection rebuildable.

## Decision

1. The normal edit form edits the `main` slot and the shared properties together:
   aliases, categories and the `infobox` object. A save always calls `edit_page()` with
   `base_revid`, so a property-only change is still an ordinary revision with an
   author, summary, minor flag, history entry and semantic diff.
2. Category membership is never changed through `CategoryBinding` directly. The form
   updates `properties.categories`; the registered projection synchronizer releases
   and creates bindings inside the revision transaction (ADR 0010/0011).
3. Edit forms prefill all property fields from the current revision and preserve
   unknown top-level property keys.
4. Every page view renders its own categories as links (parent categories on a
   Category page). Category pages separate subcategories from ordinary member pages.
5. `/move/{title}` exposes `move_page()` in the browser, including category rename
   handling, with an optional redirect at the old title. The REST move endpoint remains
   the programmatic surface.
6. `GET /api/v1/categories/` lists categories that have active members, with counts,
   so the API can enumerate the projection without walking every category page.

## Consequences

- Property edits and text edits share one conflict model and one revision path; there
  is no "metadata update" that bypasses history.
- Category membership, page categories and the category tree stay consistent because
  they read the same revision-synchronized projection.
- The edit form is larger, but it is the only place an ordinary editor needs to manage
  categorization and aliases.
- Moving a category from the browser runs the same member-revision transaction as the
  API.

## Rejected alternatives

- Direct "add to category" buttons that write `CategoryBinding` rows: two write paths,
  no revision, and a projection that can drift from `properties.categories`.
- A separate property-management page: property changes would not appear in the page's
  history or recent changes.
- Deriving categories from rendered body text in the browser: the structured
  `properties.categories` list remains the single source of truth (ADR 0010).

## Follow-up

- Browser delete/restore and protection forms remain API-only.
- Bulk category editing (HotCat-style) is not part of this decision.
