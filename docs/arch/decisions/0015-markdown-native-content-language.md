# ADR 0015: Markdown as the native content language

Status: Accepted (2026-12-05)

## Context

Djanki is a MediaWiki rewrite, so wikitext was the only main-slot content model
implemented so far. The product direction is different: native authoring uses a
**Markdown superset** (CommonMark plus wiki links, templates and parser functions),
while wikitext exists for MediaWiki compatibility — imports, the `api.php` adapter
and pages that explicitly opt into it.

Continuing to treat wikitext as the default would make every new page inherit
MediaWiki syntax and force Markdown through the compatibility layer, which is the
opposite of the intended product.

## Decision

- Add `ContentModel.MARKDOWN` (`markdown`) and make it the default for
  `create_page` and `POST /api/v1/pages/`.
- Native Markdown is CommonMark with:
  - raw HTML disabled (source HTML is escaped),
  - wiki links `[[Target|caption]]`, including file/category semantics,
  - template expansion and parser functions (`#if`, `#ifeq`, `#switch`, `#expr`,
    `#ifexist`) and common magic words,
  - CJK-safe emphasis: `**粗体**` and `*斜体*` work next to Chinese text and
    punctuation without requiring spaces; implemented by extracting CJK emphasis
    spans before CommonMark and re-inserting escaped generated HTML.
- Keep the `wikitext` content model for MediaWiki compatibility. Rendering and
  editing dispatch on the slot's content model:
  - Web UI and `action=parse` render Markdown for `markdown` and wikitext for
    `wikitext`.
  - MediaWiki `action=edit` rejects non-wikitext pages instead of silently writing
    wikitext into a Markdown page.
- Existing pages keep their current content model; there is no bulk rewrite.
- Add the `markdown-v1` contract and conformance fixture alongside `render-v1`.
  Markdown rendering is currently the Python reference implementation; the Rust
  service implements `parse-v1`/`render-v1` and remains the target for a future
  `markdown-v1` implementation behind the same boundary.

## Consequences

- New pages are Markdown unless a caller explicitly requests another textual model.
- The editor remains a plain textarea; syntax highlighting is out of scope.
- Template pages are Markdown too; template expansion substitutes parameters before
  Markdown rendering, so parser functions work in both languages.
- Search, paragraph editing and projections operate on slot text and do not depend
  on the content language.
- The MediaWiki adapter remains a wikitext island by design; mixed-language wikis
  are explicit per page, not implicit.

## Rejected alternatives

- **Stay wikitext-only.** Contradicts the product direction and makes Markdown a
  second-class import format.
- **Markdown as a post-processing layer over wikitext.** Two parsers would disagree
  about escaping and links; a distinct content model keeps dispatch honest.
- **Enable raw HTML in Markdown.** Author-supplied HTML would bypass the renderer's
  escaping guarantees.
- **Bulk-convert existing pages.** Wikitext constructs do not round-trip through
  Markdown; content-model dispatch keeps both correct.
