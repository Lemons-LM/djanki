# Parser App

`apps.parser` owns wikitext parsing. Core does not import this app; it depends only on
the boundary in `apps.core.services.parser` (`WikitextParser` protocol,
`ParsedWikitext`, `parse_wikitext`). This app registers its engine at startup. See
[ADR 0011](../arch/decisions/0011-projection-registry-and-parser-boundary.md).

## Engine

`engine.RegexWikitextParser` is the first implementation:

- Redirect directives on the first line: `#REDIRECT`, `#redirect`, `#重定向`, with an
  optional colon. The link target is returned verbatim; callers normalize it with
  `apps.core.titles.normalize_title`.
- `[[Link]]` and `[[Link|caption]]` extraction into `link_targets` (captions and
  surrounding whitespace stripped).
- Basic `{{Template}}` and `{{Template|argument}}` target extraction into
  `template_targets`; expansion is implemented by `apps.template`.
- Heading extraction into `sections` (text only), category links into
  `categories` and file links into `images` (prefix and caption removed) using the
  configured category and file namespaces.

Not implemented yet (tracked in `docs/todo.md`): full template grammar and the
complete MediaWiki link/heading grammar. These extend `ParsedWikitext` without
changing call sites.

## Component boundary and target language

[ADR 0014](../../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
makes the parser a replaceable component. The in-process `WikitextParser`
protocol and `parse_wikitext()` stay as the development and test fallback. The
production target is a stateless Rust service behind the contract
`POST /internal/v1/parse`, taking wikitext plus parse options and returning HTML plus
metadata (redirect target, links, templates). The contract does not name the engine,
so the Rust implementation can replace the regex engine without changing callers.
The service must pass the same conformance tests as the in-process implementation.

## Rendering

`render.RegexWikitextParser.render_html` (reached through
`apps.core.services.parser.render_wikitext`) renders headings, internal and
`[https://…]` external links, nested `ul`/`ol` lists, `{| ... |}` tables, `;`/`:` definition lists and
`'''bold'''`/`''italic''` to escaped HTML. Raw HTML is always
escaped, including in link captions. Templates are expanded by `apps.template`
before rendering. The browser UI consumes this output. The contract is
[render-v1](../../contracts/render-v1.md), with canonical cases in
`apps/parser/contracts/render-v1.json`. Category links are hidden, file links point at their File page, and empty
category-only paragraphs are omitted. Table attributes, embedded images and full
template grammar are not rendered yet.

## Contract and conformance

The versioned, engine-neutral fact contract is [parse-v1](../../contracts/parse-v1.md).
Its canonical cases are `apps/parser/contracts/parse-v1.json`; the Python adapter
`apps.parser.conformance` runs them. `check_parser_conformance()` returns failure
lines (an empty list means pass) and `assert_parser_conformance()` raises on any
failure. The tests run the suite against the regex engine, a stub replacement and
two deliberately broken implementations, so the suite cannot pass vacuously. A new
engine is replaceable only when this suite still passes (ADR 0014).

## Usage

```python
from apps.core.services.parser import parse_wikitext

parsed = parse_wikitext("#REDIRECT [[Foo]]")
parsed.redirect_target  # "Foo"
```

Without a registered parser, `parse_wikitext()` raises the `parser_not_configured`
domain error (HTTP 500).

## Tests

```bash
uv run pytest apps/parser/tests.py -q
```
