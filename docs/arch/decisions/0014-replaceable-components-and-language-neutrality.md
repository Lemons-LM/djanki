# ADR 0014: Replaceable components and language neutrality

Status: Accepted (2026-12-03)

## Context

Djanki is being built toward Wikimedia-scale load: millions of pages, read traffic
absorbed by a CDN, CPU-heavy wikitext parsing and full-text search, and horizontal
scaling of stateless services. The current implementation is a Django/Python modular
monolith. The core write path, projections, permissions and REST API are implemented
and covered by tests; the web UI, file storage and the MediaWiki action adapter are
partial, while parser and search are still early.

The team proposed the rule "any component can be replaced by any language at any
time". The intent is right: language must not become lock-in. The absolute form is
not verifiable, however, and it would justify microservices and polyglot complexity
before there is measured need. The core write path is also a single consistency
unit. It can change implementation language, but it cannot be split across processes
without an explicit decision.

## Decision

Adopt an explicit replaceability contract instead of an absolute language-swap rule.

- **Replaceability contract.** Every component MUST (a) expose a versioned contract,
  (b) own its data with a single writer, (c) communicate with other components only
  over the network or a message bus, (d) be independently deployable with health and
  readiness endpoints, and (e) pass a conformance test suite that a stub
  implementation can also pass. Language is an implementation detail behind that
  contract.
- **The transactional core is one component.** The `core` write path owns the
  revision, slot, content, title and category transaction. Its implementation
  language may change, but its consistency boundary may not be split without a new
  ADR.
- **Contract-first interfaces.** The public HTTP API is OpenAPI 3 (ADR 0006).
  Internal synchronous calls use versioned JSON over HTTP under `/internal/v1/`;
  gRPC/protobuf is allowed for hot paths only when the semantic contract stays the
  same. Asynchronous events use a versioned envelope and are published through a
  transactional outbox plus relay.
- **Data ownership.** Each table has exactly one writing component. Cross-component
  reads go through APIs, read models or events. The database schema is a versioned
  contract; external readers use stable views.
- **Rust for parser and search first.** The first production implementations of
  `parser` and `search` are Rust services. The contracts (`parse`, `index`, `query`)
  do not name the engine, so tantivy, OpenSearch or another engine can replace the
  implementation.
- **Justify every new service.** A component is extracted only for independent
  scaling, a measured language-level performance gain, or a security/blast-radius
  reason. Otherwise it stays in the modular monolith.
- **Replaceability test.** A component counts as replaceable only when a stub
  implementation can be substituted and the conformance tests pass in CI.

## Consequences

- The parser boundary from ADR 0011 becomes a process boundary in production. The
  in-process `WikitextParser` protocol remains as a test and development fallback;
  the service contract is the source of truth.
- Search becomes an event consumer plus a query service instead of an in-process
  projection. The core write path publishes `revision.created` and
  `revision.deleted` events through the outbox.
- Contract tests, versioning, observability and deployment units become first-class
  costs. They are paid only when a component is extracted; the monolith pays nothing
  extra today.
- The Django core, auth and session handling, admin and the current REST API stay in
  place. The tested domain core is not rewritten.
- Language choices are per component: Python/Django for the transactional core,
  Rust for parser and search, Go when the stateless read/gateway tier is built, and
  whatever fits for web UI and file storage.

## Rejected alternatives

- **"Any component, any language, any time" as an absolute rule.** Not testable,
  encourages rewrites and premature distribution, and hides the cost of contract
  maintenance.
- **Microservices now.** The domain is still evolving (web UI, parser, search,
  files). Splitting before the contracts stabilize adds deployment and debugging
  cost with no scale benefit.
- **A shared database for all components.** Direct writes from multiple services
  break ownership, ordering and transactional guarantees; direct reads bind
  consumers to the schema.
- **Rewriting the core in Go or Rust now.** The write path is low-QPS. A rewrite
  would re-earn the invariant test suite and lose the Django admin, ORM and DRF
  tooling for no measured gain.
- **One language for the whole system.** Parser and search are CPU-bound (Rust),
  the read and edge tier benefits from Go's concurrency and ecosystem, and the
  write core benefits from Django's batteries.

## Follow-up work

- Implement the Rust parser service and its contract tests; keep the in-process
  parser for tests.
- Add the transactional outbox and the event envelope to the core write path.
- Define search index and query contracts; implement the Rust indexer and query
  service.
- Add the component catalog and replaceability checklist in
  [`docs/arch/components.md`](../components.md).
- Extract a Go read/gateway tier only after profiling shows that origin read QPS or
  framework CPU justifies it.
- Add a contract-test harness shared by the Python, Rust and future Go
  implementations.
