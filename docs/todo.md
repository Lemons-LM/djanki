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
- Test factories (`tests/factories.py`), query-count regression tests for the hot
  read paths, pytest-cov at 85% in CI.
- Production hardening: DRF throttling (anon 60/min, user 240/min) and
  `CSRF_TRUSTED_ORIGINS` from env in prod settings.
- Static/media settings, production JSON logging and proxy SSL header configuration.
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
| Category rename/move handling | `apps/property` | Renaming a category title re-points active bindings (members listing exists; rename handling does not). |
| Cascading protection | `apps/core/protection.py` | Protect pages transcluded into a protected page; add tests for the cascade. |
| Unified operation log/special page | `apps/special`, core/user/property | Move/delete/protect/block/upload events queryable by target and time. |
| i18n | models/API/docs | `gettext_lazy`, message files and a documented language policy. |

### P3 — engineering and operations

| Item | Location | Acceptance |
| --- | --- | --- |
| Web UI | `apps/webui` | Title resolution → 301 alias/redirect semantics and page rendering are implemented. |
| File upload/storage | `apps/file` | Storage backend, upload/download endpoints and file revisions/metadata. |
| Search | `apps/search` | Index rebuild from revisions and a query API. |
| Extension/hook system | `apps/extension` | Documented hook points and a safe extension registration API. |
| Template support | `apps/template` | Template parsing/transclusion integrated with the parser. |
| Production authentication | settings/API | OAuth and bot-password authentication. |

## Historical note

The pre-refactor audit identified circular non-null page foreign keys, three title
sources of truth, a broken title-sync signal, split revision IDs, permission seeding
before `Permission` creation, non-atomic writes, and broken category timestamps. Those
issues were resolved by the model reset and the services described in the ADRs.
