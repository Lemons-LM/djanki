# Markdown Parser Contract v1

Status: current. Contract name `markdown-parser`, version `1`.

[ADR 0014](../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
makes the parser a replaceable component. Native Markdown (ADR 0015) therefore has
its own engine-neutral fact contract, alongside
[parse-v1](parse-v1.md) for wikitext and [markdown-v1](markdown-v1.md) for rendering.

## Service endpoint

`POST /internal/v1/parse-markdown`:

```bash
curl -X POST http://127.0.0.1:8787/internal/v1/parse-markdown \
  -H 'Content-Type: application/json' \
  -H "X-Djanki-Internal-Token: $DJANKI_INTERNAL_TOKEN" \
  -d '{"markdown": "[[Foo]] {{Bar}} [x](https://example.com)"}'
```

- The shared token comes from `DJANKI_INTERNAL_TOKEN`. When it is empty the Django
  route returns `404`; the Rust service does the same.
- Requests must be JSON with a `markdown` string of at most 1,000,000 characters.
- Successful responses carry `X-Djanki-Contract: markdown-parser/1`.
- The Django route is excluded from the public OpenAPI document.

## Request

```json
{"markdown": "string"}
```

No implementation may depend on Python, Django or a specific Markdown library.

## Response

```json
{
  "link_targets": ["Foo"],
  "template_targets": ["Bar"],
  "external_links": ["https://example.com"],
  "images": ["Photo.png"]
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `link_targets` | `string[]` | Raw `[[...]]` targets in document order, captions and surrounding whitespace removed, deduplicated. |
| `template_targets` | `string[]` | Raw `{{...}}` transclusion names in document order, without parameters, deduplicated. |
| `external_links` | `string[]` | Absolute `http`/`https` URLs from inline `[label](https://…)` links and autolinks `<https://…>`, in document order, deduplicated. |
| `images` | `string[]` | File/Image link targets from `[[File:...]]` / `[[Image:...]]` in document order, without the namespace prefix. |

Images (`![alt](…)`), relative links, fragment-only links, `mailto:` and other
schemes are not reported as external links. The caller canonicalizes link and
transclusion targets with `apps.core.titles.normalize_title`; the contract reports
raw targets only.

## Conformance suite

Canonical cases live in
[`apps/parser/contracts/parse-markdown-v1.json`](../../apps/parser/contracts/parse-markdown-v1.json).
Each case is
`{"name", "markdown", "expected": {"link_targets", "template_targets",
"external_links", "images"}}`. The file declares `"contract": "markdown-parser"`
and `"version": 1`.

Python adapters use `apps.parser.conformance`:
`check_markdown_conformance()` returns failure lines, and
`assert_markdown_conformance()` raises on any failure. The Rust service runs the same
fixture under `cargo test`. Adding a field is backward compatible; removing or
re-typing one requires a new version.
