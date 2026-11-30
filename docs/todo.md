# Djanki TODO

Status as of 2026-11-29 (updated after IP/range blocks). The original P0/P1 defect list has been resolved or superseded
by the core refactor; this document tracks the remaining work. Development guides are
in [development](development/index.md).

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
- Configurable namespace registry: built-in namespaces can be extended or overridden
  through `DJANKI_NAMESPACES`; title parsing, case rules and the namespaces API use
  the configured definitions.
- Test factories (`tests/factories.py`), query-count regression tests for the hot
  read paths, pytest-cov at 85% in CI.
- Production hardening: DRF throttling (anon 60/min, user 240/min) and
  `CSRF_TRUSTED_ORIGINS` from env in prod settings.
- Scope docs for the `webui`, `search`, `special` and `extension` apps.

## Remaining backlog

### P1 — correctness and architecture

| Item | Location | Acceptance |
| --- | --- | --- |
| Autoblock triggers | `apps/user/models/block.py`, services | Blocking a user with `autoblock=True` derives a block for their last-used IP; soft (edit-only) IP blocks. |
| Uniform service result types | `apps/core/services/*` | Write services return an explicit result/command object instead of a mix of model, `None` and exceptions. |

### P2 — MediaWiki compatibility and domain modelling

| Item | Location | Acceptance |
| --- | --- | --- |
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
| Coverage and factories | `pyproject.toml`, tests | `pytest-cov` threshold in CI; shared factories for pages/revisions/users. |
| Static/media/logging config | `config/settings/base.py`, `prod.py` | `MEDIA_URL`, `STATICFILES_DIRS`, structured logging and proxy SSL header. |
| Remaining app docs | `docs/apps/extension`, `parser`, `search`, `special`, `webui` | Each empty app doc has scope, interfaces and non-goals. |
| Web UI | `apps/webui` | Title resolution → 301 alias/redirect semantics and page rendering are implemented. |
| File upload/storage | `apps/file` | Storage backend, upload/download endpoints and file revisions/metadata. |
| Search | `apps/search` | Index rebuild from revisions and a query API. |
| Extension/hook system | `apps/extension` | Documented hook points and a safe extension registration API. |
| Template support | `apps/template` | Template parsing/transclusion integrated with the parser. |
| Production hardening | settings/API | OAuth/bot passwords, rate limiting, `CSRF_TRUSTED_ORIGINS`, secret rotation guidance. |
| Performance regression tests | API/tests | Query-count assertions for page lists, revision history and title/category lookups. |
| Production migration plan | docs/development/migrations.md | A migration path from the reset schema to a release deployment. |

## Historical note

The pre-refactor audit identified circular non-null page foreign keys, three title
sources of truth, a broken title-sync signal, split revision IDs, permission seeding
before `Permission` creation, non-atomic writes, and broken category timestamps. Those
issues were resolved by the model reset and the services described in the ADRs.
