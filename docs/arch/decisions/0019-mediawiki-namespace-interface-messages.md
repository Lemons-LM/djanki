# ADR 0019: Interface messages in the MediaWiki namespace

- **Status:** Accepted
- **Date:** 2026-12-06
- **Supersedes:** none

## Context

Djanki already uses Django gettext for interface strings. Translators can change
them at build time, but a wiki operator cannot reword a label, help text or error
without editing templates and redeploying. MediaWiki solves this with the
`MediaWiki:` namespace: one page per message key, language subpages, and an
`editinterface` right. The repository already reserved namespace 8 and left a
comment in `base.html` naming this seam.

The requirement is broader than labels: almost any interface text should be
editable in the wiki, including the site stylesheet and script. At the same time
the existing i18n design must keep working: catalog translations, language
switching and the English source strings are already shipped.

## Decision

### Keys are the English source text by default

`{% ui "Edit" %}` is both the lookup key and the English default. Existing
`{% translate "Edit" %}` tags were mechanically converted, so the gettext msgid
and therefore every existing catalog entry still match. New code may use a
stable dotted key with an explicit default:

```django
{% ui "page.edit" "Edit" %}
{% ui "revision.label" "Revision %(rev)s" rev=revision.pk %}
```

`apps/interface/contracts/messages.json` is a generated catalogue of literal
keys. `manage.py extract_interface_messages` regenerates it;
`--check` fails CI when a template gained a key without regenerating.

### Storage is a page, not a settings table

A message override is the main-slot text of a page in namespace 8:

- `MediaWiki:<key>` is the language-neutral site default;
- `MediaWiki:<key>/<language>` overrides it for one language.

Because these are ordinary pages, history, diffs, watchlists, patrol,
protection and the operation log all work without a second editing system.
`InterfaceMessage` is a rebuildable projection keyed by `(key, language)`, synced
inside the revision transaction by the core projection registry and released on
delete/restore. Rebuild with `manage.py rebuild_interface_messages [--check]`.

### Resolution order

1. exact language page (`zh-hans`);
2. base language (`zh`) and configured variants of the language;
3. the language-neutral site page;
4. the explicit default, the generated registry default, or the key;
5. Django gettext for that English default.

Parameters accept both Django's `%(name)s` and MediaWiki's `$1`/`$name`.
`interface.text` is a filter hook, so a plugin may post-process the resolved
value.

### Permissions

Namespace-8 pages are code-like content. `can(user, action, page)` requires
`core.edit_interface` in addition to the action right for any page in the
namespace; `create_page` checks it before the page row exists. The
`interface-admin` group gains `core.read`, `core.edit_page` and `core.move_page`
so its members can actually edit interface pages. `Special:AllMessages` lists
keys, defaults, current overrides and edit/create links for holders of the
right.

### Site assets

`MediaWiki:Common.css` and `MediaWiki:Common.js` are injected as a `<style>`
block in the head and a `<script>` block at the end of the body. They are
language-neutral, unescaped and trusted: only interface administrators can write
them. `MediaWiki:Sidebar` and gadget registration are deliberately not part of
this decision.

### Search and rendering

Interface pages are configuration, not articles. The search projection skips
namespace 8 and the query excludes it. Rendered article HTML passes through the
`render.html` filter after the parser/renderer contract, so plugins can wrap or
annotate output without replacing the engine.

## Consequences

- Operators can change almost every template string without a deploy, per
  language, with full revision history.
- The default path remains gettext; an empty database behaves exactly as before.
- One cache generation is bumped on every write. Readers use an in-process
  cache with a 60-second backstop, so a second worker can lag briefly.
- Five plural `{% blocktranslate %}` strings remain gettext-only for now; plural
  and grammatical-gender overrides need a message syntax decision.
- Interface pages must not be treated as content by search, feeds or article
  counts. Those exclusions are explicit.
- Site CSS/JS is an intentional script-injection surface. The permission gate is
  the security boundary; the content is not sanitized.

## Rejected alternatives

- **A database settings table with an admin form.** Loses page history,
  diffs, watchlists and protection, and duplicates the page system.
- **Regex or DOM post-processing of every response.** Fragile, slow and unable
  to distinguish one label from another.
- **Replacing gettext with a database message store.** Breaks the existing
  catalogs and the standard Django translation workflow.
- **Storing CSS/JS in the message projection only.** The page revision is the
  useful audit trail; the projection is an index, not the source of truth.

## Follow-up work

- Plural/context message syntax (`{{PLURAL:...}}` or ICU MessageFormat).
- A `MediaWiki:Sidebar` parser and a gadget registry on top of site assets.
- Cache invalidation through a shared cache backend for multi-worker
  deployments; the 60-second TTL bounds staleness today.
