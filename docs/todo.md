# Djanki TODO

Status as of 2026-11-30 (updated after title and operations follow-ups). The original
P0/P1 defect list has been resolved or superseded by the core refactor; this document
tracks the remaining work. Development guides are in [development](development/index.md).

## Completed

- Unified `Revision` + `Content` + `RevisionSlot`; one revision is a complete snapshot.
- Global numeric revid plus readable `p{page_id}-r{number}` slug.
- Page create/edit/move/delete/restore/protect/suppress services with transactions and
  `base_revid` conflict detection.
- Titles as properties with primary/aliases and release-preserving `TitleBinding`.
- Category bindings projected from `properties.categories` with release history and a
  rebuild command.
- Structured `PageProtection` + append-only `ProtectionLog`.
- Append-only `Block` history with expiry, block/unblock services and API.
- Autoblocks derived from a user's last-used IP; linked soft IP blocks reject writes
  while allowing reads and are lifted with their source user block.
- Core mutation services use a consistent `WriteResult[T]` success envelope.
- Per-model permissions, `post_migrate` group seeding, object-level `can()`/`require()`.
- DRF `/api/v1/`, OpenAPI, error envelope, anonymous-read policy.
- SQLite test matrix, PostgreSQL CI job, pre-commit, mypy/django-stubs, LICENSE.
- English architecture, app, API, route and development documentation.
- Projection registry (`apps/core.projections`): `core` no longer imports
  `apps.property`; projections register at startup (ADR 0011).
- Parser boundary: `WikitextParser` protocol + `parse_wikitext()` in core,
  `RegexWikitextParser` engine in `apps/parser` (ADR 0011).
- `gc_content` management command deletes unreferenced `Content` rows and reports
  reclaimed bytes.
- Category member/history selectors and `/api/v1/categories/{members,bindings}/`
  endpoints.
- Category page moves and swaps update member properties in revisions and preserve
  category binding release history atomically.
- Protection service split into `services/protection.py`; `edit_conflict()` unifies
  conflict payloads; shared `common/utils.actor_name` and `common/admin` read-only
  base classes.
- IP/range blocks (ADR 0012): `Block` targets users, IPs or CIDR ranges;
  `BlockedIpMiddleware` rejects anonymous traffic from blocked addresses; polymorphic
  `/api/v1/blocks/` endpoints.
- Revision comparison: `GET /api/v1/revisions/{lookup}/diff/` with unified text
  diffs and semantic property diffs; `GET /api/v1/namespaces/` exposes the registry.
- Paginated `/api/v1/recent-changes/` feed for newest visible page revisions.
- Revision API metadata includes parent, minor/bot flags, main-slot size and SHA-1;
  slot-level diffs and revision comparisons are available.
- The `/api.php` compatibility adapter supports thin `query`, `edit` and `move`
  translations to the core services.
- Revisions support additional named slot roles and content-model identifiers without
  changing the `Revision` model; unchanged extension slots carry forward on edits.
- Configurable namespace registry: built-in namespaces can be extended or overridden
  through `DJANKI_NAMESPACES`; title parsing, case rules and the namespaces API use
  the configured definitions.
- Test factories (`tests/factories.py`), query-count regression tests for the hot
  read paths, pytest-cov at 85% in CI.
- Production hardening: DRF throttling (anon 60/min, user 240/min) and
  `CSRF_TRUSTED_ORIGINS` from env in prod settings.
- Static/media settings, production JSON logging and proxy SSL header configuration.
- Initial `/wiki/{title}` rendering with read-permission checks and permanent
  alias/redirect canonicalization.
- Server-rendered main-slot editing at `/wiki/{title}/edit`, with service-level
  permissions, optimistic revision checks, and conflict draft preservation.
- Bounded template transclusion with positional/named parameters and cycle protection,
  integrated with parser target extraction and browser rendering.
- Template transclusion bindings and bounded cascading protection, synchronized on
  revisions and rebuildable with `rebuild_template_bindings`.
- Synchronous, named extension hooks and a unified operation log with target/time
  filters at `/api/v1/operations/`.
- English/Simplified Chinese locale negotiation and a gettext catalog workflow,
  with translated operation-history labels and API messages.
- Revision-synchronized current-page search with a rebuild/check command and
  paginated read-permission-aware query endpoint.
- Storage-backed file uploads and downloads with immutable file revision metadata,
  optimistic replacement conflicts, and file move events.
- Hashed, expiring/revocable bot passwords and OAuth2 bearer-token introspection
  with production HTTPS configuration and local permission enforcement.
- Title collation/limits: title character and UTF-8 byte limits are documented and
  tested separately, along with namespace case rules.
- First-release migration plan from the reset schema is documented in
  `docs/development/migrations.md`.
- Production `DJANGO_SECRET_KEY` storage and coordinated rotation guidance.
- Scope docs for the `webui`, `parser`, `search`, `special` and `extension` apps.

## Remaining backlog

### P1 — correctness and architecture

| Item | Location | Acceptance |
| --- | --- | --- |

### P2 — MediaWiki compatibility and domain modelling

| Item | Location | Acceptance |
| --- | --- | --- |
| Namespace registry as data | `apps/core/namespaces.py` | Namespaces can be added without a code change; UI/API expose names and case rules. |
| MediaWiki action API adapter | `apps/api/mediawiki/` | `action=query/edit/move` translates to core services; no domain logic in the adapter. |
| Revision metadata/diff | `apps/core/models/revision.py`, API | Parent/size/sha1/minor/bot plus slot-level diff and revision comparison endpoints. |
| Content models/slots | `apps/core/constants.py`, services | Additional slot roles and content models can be created without changing `Revision`. |
| Category rename/move handling | `apps/property` | Renaming a category title re-points active bindings (members listing exists; rename handling does not). |
| Cascading protection | `apps/core/protection.py` | Protect pages transcluded into a protected page; add tests for the cascade. |
| Unified operation log/special page | `apps/special`, core/user/property | Move/delete/protect/block/upload events queryable by target and time. |
| i18n | models/API/docs | `gettext_lazy`, message files and a documented language policy. |
| Title collation/limits | `apps/core/titles.py` | Documented and tested character/byte limits and namespace case rules. |

### P3 — engineering and operations

| Item | Location | Acceptance |
| --- | --- | --- |

## Historical note

The pre-refactor audit identified circular non-null page foreign keys, three title
sources of truth, a broken title-sync signal, split revision IDs, permission seeding
before `Permission` creation, non-atomic writes, and broken category timestamps. Those
issues were resolved by the model reset and the services described in the ADRs.
