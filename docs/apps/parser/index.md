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

Not implemented yet (tracked in `docs/todo.md`): full template grammar,
categories-in-wikitext, section structure. These extend `ParsedWikitext` without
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
