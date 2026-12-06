# Component Contracts

Versioned, implementation-neutral contracts between Djanki components, as required
by [ADR 0014](../arch/decisions/0014-replaceable-components-and-language-neutrality.md).
Each contract names its version, its request and response shapes, and the
conformance fixture that every implementation must pass.

| Contract | Version | Contract file | Conformance fixture | Python adapter |
| --- | --- | --- | --- | --- |
| Wikitext parser (facts) | 1 | [parse-v1.md](parse-v1.md) | `apps/parser/contracts/parse-v1.json` | `apps.parser.conformance` |
| Wikitext renderer (HTML) | 1 | [render-v1.md](render-v1.md) | `apps/parser/contracts/render-v1.json` | `apps.parser.conformance` |
| Markdown renderer (HTML) | 1 | [markdown-v1.md](markdown-v1.md) | `apps/parser/contracts/markdown-v1.json` | `apps.parser.conformance` |
| Search | 1 | [search-v1.md](search-v1.md) | `apps/search/contracts/search-v1.json` | `apps.search.conformance` |
| Outbox events | 1 | [events-v1.md](events-v1.md) | Envelope tests in `apps/core/tests/test_outbox.py` | `apps.core.services.events` |
| Hooks and plugins | 1 | [hooks-v1.md](hooks-v1.md) | `apps/extension/tests.py` | `common.hooks`, `apps.extension.plugins` |

The public REST API contract is generated from OpenAPI at `/api/schema/` and is
described in [API docs](../apps/api/index.md); it is not duplicated here. Internal
synchronous contracts live under `/internal/v1/`, and asynchronous events use the
versioned envelope described in [components](../arch/components.md).

## Adding a contract

1. Write the page here and bump/declare the version.
2. Check the canonical fixture into the owning app (JSON, not prose-only).
3. Add conformance tests in CI, including a stub implementation that passes and a
   deliberately broken implementation that fails.
4. Link the contract from the owning app's `docs/apps/<app>/index.md`.
