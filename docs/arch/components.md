# Components and Replaceability

This document turns [ADR 0014](decisions/0014-replaceable-components-and-language-neutrality.md)
into operational rules: the component catalog, the contracts between components, and
the checklist that decides whether a component is genuinely replaceable.

The rule is not "any language at any time". The rule is: **a component is replaceable
only behind a versioned contract, with single data ownership, network-only
communication, independent deployment and a passing conformance suite.** Language is
an implementation detail behind that contract.

## Principles

1. **Contract first.** No component talks to another through imported code, shared
   memory, a shared ORM model or `pickle`. Cross-component calls go over HTTP/gRPC or
   a message bus.
2. **One writer per table.** Each table has exactly one writing component. Reads by
   another component go through an API, a read model or an event.
3. **Language is not an interface.** No contract mentions Python, Go, Rust, Django or
   a specific search engine.
4. **The transactional core is one component.** The `core` write path may change
   implementation language but may not be split across processes without a new ADR.
5. **Extraction must be earned.** A service is extracted for independent scaling, a
   measured language-level performance gain, or blast-radius/security reasons. A
   modular monolith with clean seams is the default.
6. **Replaceability is tested, not claimed.** A stub implementation must be able to
   replace the component and pass the same conformance tests in CI.

## Component catalog

| Component | Owns | Contract | Current implementation | First target | Extraction trigger |
| --- | --- | --- | --- | --- | --- |
| Core write service (`core`) | Pages, revisions, slots, content, titles, protection, permissions, blocks | `/internal/v1/...` + outbox events | Django/Python | Django/Python | Write throughput or a team boundary (unlikely) |
| Public API (`api`) | MediaWiki-compatible REST surface | OpenAPI 3 at `/api/schema/` | DRF/Python | DRF/Python, optionally fronted by a Go gateway | Origin read QPS, auth or rate-limit needs |
| Parser (`parser`) | Stateless wikitext facts and HTML conversion | `POST /internal/v1/parse` (parse-v1), render-v1 | Rust service `services/parser` + Python regex fallback | Rust renderer (parse-v1 delivered) | Decided: first production implementation is Rust |
| Search indexer (`search`) | Search index state derived from changes | Event consumer for `revision.*` | Database `icontains` projection | Rust + tantivy | Search feature and index scale |
| Search query (`search`) | Query results and snippets | `GET /internal/v1/search` | Database `icontains` | Rust + tantivy, or OpenSearch | Search relevance and scale |
| Read API / gateway (to build) | Stateless reads, auth, aggregation, rate limiting | Public OpenAPI | Not implemented | Go | Web UI work or read-scale profiling |
| Web UI (`webui`) | Browser presentation | Public API only | Not implemented | TBD | UI work |
| File service (`file`) | File metadata and binary storage | Metadata API + S3-compatible storage | Metadata model only | TBD | Upload/storage work |
| Workers (`core`, `search`) | Rebuilds, cache invalidation, indexing | Event and job contracts | Django management commands | Go or Rust workers | Batch scale |

The catalog is intentionally small. Splitting a row into several services requires a
new ADR that names the consistency boundary and the failure model.

## Current contract status

| Component | Versioned contract | Conformance tests |
| --- | --- | --- |
| Parser | [parse-v1](../contracts/parse-v1.md) and [render-v1](../contracts/render-v1.md), fixtures under `apps/parser/contracts/` | `apps/parser/tests.py` (Python reference, stub and broken implementations) and `services/parser` `cargo test` (Rust parse-v1) |
| Public API | OpenAPI 3 at `/api/schema/` | `apps/api/tests/` |
| Core write service | Not yet written as `/internal/v1/` contract; covered by service tests | `apps/core/tests/` |
| Internal endpoints | [parse-v1](../contracts/parse-v1.md) over `POST /internal/v1/parse`; [search-v1](../contracts/search-v1.md) over `GET /internal/v1/search`; shared-token gated | `apps/api/tests/test_internal_api.py` |
| Search | [search-v1](../contracts/search-v1.md), fixture `apps/search/contracts/search-v1.json` | `apps/search/tests.py` — database backend, independent in-memory backend, and a deliberately broken backend |
| Events / outbox | [events-v1](../contracts/events-v1.md); `revision.created`, `revision.deleted`, `revision.restored` written transactionally | `apps/core/tests/test_outbox.py` — recording, rollback, relay retry and idempotent re-run |

Phase 0 is now largely complete: parser (facts and rendering), search and the event
envelope have checked-in contracts and tests that a different implementation can
pass, and CI runs those suites as an explicit contract-conformance step. Phase 1 is
delivered for parse-v1: the Rust service in `services/parser` passes the same
conformance fixture, and Django can call it through `DJANKI_PARSER_SERVICE_URL`. The
Rust renderer and the outbox-driven search indexer remain; the core write service
still lacks a written `/internal/v1/` request contract.

## Contracts

### Public HTTP API

- OpenAPI 3 is generated by drf-spectacular at `/api/schema/`.
- Paths are versioned under `/api/v1/`.
- Errors use the shared envelope `{"error": {"code", "message", "details"}}`.
- `base_revid` remains mandatory for mutations; conflicts return `409`.

### Internal synchronous services

- Paths live under `/internal/v1/` and are not exposed through the public ingress.
- Payloads are JSON. Hot paths may use gRPC/protobuf, but the semantic contract must
  stay identical.
- Every call has a timeout budget; callers implement retry with jitter and a circuit
  breaker for non-idempotent operations.
- Services expose `/healthz` and `/readyz`.

### Asynchronous events

Events are published through a transactional outbox: the event row is written in the
same transaction as the domain change, and a relay publishes it afterwards. This
avoids the dual-write problem where the database commits but the event is lost (or
vice versa).

Envelope:

```json
{
  "id": "018f4c2a-...",
  "type": "revision.created",
  "version": 1,
  "occurred_at": "2026-12-03T06:00:00Z",
  "producer": "core",
  "payload": {}
}
```

- Delivery is at-least-once. Consumers must be idempotent by `id`.
- `version` is per event type. Additive fields are backward compatible; breaking
  changes require a new version and a migration window.
- The transport (Redis Streams, NATS, Kafka) is an operational choice, not part of the
  contract. Consumers see the same envelope regardless of transport.

### Data

- Migrations are the schema source of truth.
- External readers use stable views, not base tables.
- No component writes another component's tables, including "just this once".

## Replaceability checklist

A component is replaceable only when every box is checked:

- [ ] A versioned contract is checked into the repository.
- [ ] Conformance tests exist and run in CI.
- [ ] A stub implementation can replace the component and pass the tests.
- [ ] The component owns its data; no other component writes its tables.
- [ ] All cross-component communication is over the network or the message bus.
- [ ] The component is independently deployable (container, health/readiness).
- [ ] Configuration comes from the environment; no shared filesystem or runtime
      state.
- [ ] Failure isolation: timeouts, retries, idempotency and circuit breaking are
      defined.
- [ ] Observability: structured logs, metrics and traces with correlation ids.
- [ ] A rollback and data-migration plan is documented.

## Phased extraction

| Phase | Work | Exit criterion |
| --- | --- | --- |
| 0 | Keep the modular monolith; define contracts and the catalog | Contracts and tests are checked in |
| 1 | Rust parser service | Delivered for parse-v1: `services/parser` passes the fixture and Django can call it; Rust rendering remains |
| 2 | Transactional outbox and event envelope | Events are delivered at least once; replay works |
| 3 | Rust search indexer and query service | Index/query conformance tests pass; full rebuild works |
| 4 | Go read/gateway tier | Read p95 and cost targets are met |
| 5 | Core implementation-language change (optional) | New ADR with migration and rollback plan |

Phase 0 costs nothing beyond writing the contracts. Phase 1's parse half is done;
the Rust renderer and phases 2–3 are the remaining planned Rust work. Phase 4 happens
only when measurements justify it. Phase 5 is not planned.

## Non-goals

- Microservices by default.
- Multiple language SDKs before a second consumer exists.
- Splitting the transactional core across processes.
- Sharing database writes between components.
- Rewriting a working, tested component for language purity.
