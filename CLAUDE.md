# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Djanki is a MediaWiki rewrite in Django (Python >=3.12, Django >=6.0.3, GPL-3.0). The architectural goals, from `docs/arch/new_arch.md`:

1. Python instead of PHP.
2. Everything is a property — including page titles — so it can be updated uniformly.
3. MediaWiki tools/functions should remain usable on Djanki.
4. RESTful API instead of `api.php?action=...`.

The core write path (native Markdown content model, wikitext compatibility), `user`, the REST API, the MediaWiki compatibility adapter, server-rendered web UI including content/property editing, page moves and the `/special/` suite, revision-synchronized search, file upload/download, operation log, MediaWiki-namespace interface messages, the typed hook/plugin host, template transclusion and Lua modules, paragraph locks/merge proposals, the link-graph/external-link projections, the transactional outbox and the Rust parse-v1/markdown-parser/render-v1/markdown-v1/search-v1 services are implemented. The current release scope is complete; `docs/todo.md` lists deferred future goals such as Scribunto/Lua and full MediaWiki parity. The user & user-rights module (preferences, password reset/email confirmation, `Special:UserRights`, group grants with expiry, autoconfirmed promotion, patrol, block/unblock forms, contributions, and recent-changes filters/feeds) is implemented; see `docs/arch/mw-feature-survey.md` and ADR 0018.

## Commands

Dependencies are locked with `uv` (`uv.lock`).

```bash
uv sync --extra dev                 # install runtime + dev deps (includes lupa)
uv sync --extra lua                 # runtime + the optional Lua module runtime
uv run python manage.py runserver   # defaults to config.settings.dev
uv run python manage.py migrate
uv run python manage.py makemigrations
uv run python manage.py seed_groups  # idempotent group/permission seeding
uv run python manage.py rebuild_title_bindings --check
uv run python manage.py rebuild_category_bindings --check
uv run python manage.py rebuild_link_bindings --check
uv run python manage.py relay_outbox        # deliver pending outbox events
uv run python manage.py rebuild_file_usage --check
uv run python manage.py rebuild_interface_messages --check
uv run python manage.py extract_interface_messages --check  # generated {% ui %} key registry
uv run python manage.py plugins [--hooks] [--json] [--check]
uv run python manage.py push_search_index   # reset + push the Rust search index

cargo test --manifest-path services/parser/Cargo.toml   # Rust parse-v1/render-v1
cargo test --manifest-path services/search/Cargo.toml   # Rust search-v1
cargo run --release --manifest-path services/parser/Cargo.toml
cargo run --release --manifest-path services/search/Cargo.toml
uv run python manage.py shell

uv run pytest                                    # all tests
uv run pytest apps/core/tests -q                 # one app
uv run pytest apps/core/tests/test_pages.py -q   # one file
uv run pytest apps/core/tests/test_pages.py::test_create_page_creates_two_slots_and_primary_binding -q
uv run pytest -k "title" -q                      # by name

uv run ruff check .                 # lint (line-length 100)
uv run black .                      # format (line-length 100)
uv run mypy apps config             # type check
uv run pre-commit run --all-files   # local hooks
```

Fresh-database verification (use a temporary path, not your dev database):

```bash
rm -f /tmp/djanki-fresh.sqlite3
DJANGO_DB_PATH=/tmp/djanki-fresh.sqlite3 uv run python manage.py migrate --noinput
DJANGO_DB_PATH=/tmp/djanki-fresh.sqlite3 uv run python manage.py shell -c \
  "from django.contrib.auth.models import Group; print({g.name: g.permissions.count() for g in Group.objects.all()})"
```

Expected group counts: `user: 3`, `autoconfirmed: 5`, `sysop: 12`, `interface-admin: 5`, `bot: 4`, `suppress: 2`, `bureaucrat: 2`.

## Settings

Split in `config/settings/`:

- `base.py` — shared settings, SQLite (`DJANGO_DB_PATH` override), `AUTH_USER_MODEL = 'user.WikiUser'`, `DEFAULT_AUTO_FIELD`, DRF + drf-spectacular, `REST_FRAMEWORK` and `SPECTACULAR_SETTINGS`.
- `dev.py` — `DEBUG=True`; this is what `manage.py` loads by default and what pytest uses.
- `test.py` — PostgreSQL settings for CI (`DB_*` env vars, no SSL redirect).
- `prod.py` — PostgreSQL; requires env vars `DJANGO_SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, optionally `DB_HOST`/`DB_PORT`; required values use `os.environ[...]` so startup fails fast; enforces HTTPS/secure cookies and `X_FRAME_OPTIONS="DENY"`.

Run a one-off command against another settings module with `DJANGO_SETTINGS_MODULE=config.settings.prod ...`.

## Architecture

### Component language boundaries

Components are language-neutral behind versioned contracts (ADR 0014, `docs/arch/components.md`). The transactional core is one component: its implementation language may change, but its consistency boundary does not split without a new ADR. Parser and search are Rust-first services; the stateless read/gateway tier may use Go. Contract-first rules: OpenAPI for public HTTP, versioned JSON under `/internal/v1/` for internal calls, a versioned event envelope delivered through a transactional outbox, and one writing component per table.

### App layout

Apps live under `apps/<name>` and are registered as `apps.<name>` in `INSTALLED_APPS`, so their Django app labels are the short names (`core`, `user`, `property`, ...). Each app follows the same package shape: `models/`, `views/`, `migrations/`, plus `apps.py`, `admin.py`, and a `tests/` package (or `tests.py`).

Domain responsibilities (from `docs/arch/apps.md`):

| App | Responsibility |
| --- | --- |
| `core` | Pages, revisions, slots, titles, redirects, protection, permissions, services |
| `user` | Users, groups, permissions, preferences, group grants/expiry, block history, login/logout, email flows, watchlist |
| `api` | DRF REST API and the MediaWiki `query/edit/move` compatibility adapter |
| `webui` | Server-rendered read/edit/history/revision/recent-changes/search/file-description/watchlist/paragraph-review routes, sign-in/registration, canonicalization, template expansion, content-model rendering (Markdown or wikitext), the design system (`static/webui/`) and History API fragment navigation (ADR 0017) |
| `parser` | Rust parse-v1/render-v1/markdown-v1 service with a Python fallback; native Markdown + wikitext compatibility |
| `search` | Database projection (public path) + Rust search-v1 service (`services/search`) fed by the outbox sink |
| `special` | Operation log, `/special/` listings and maintenance actions |
| `file` | File metadata, uploads/downloads, permissions, move events and the file-usage projection |
| `property` | `CategoryBinding` projection and rebuild services |
| `extension` | Typed action/filter hook contracts and the plugin host |
| `interface` | MediaWiki-namespace interface messages, site CSS/JS and `Special:AllMessages` |
| `template` | Bounded transclusion, parser functions/magic words and template bindings |

`common/` holds cross-package helpers with no `apps.*` imports (`utils.actor_name`,
read-only `admin` base classes); `infrastructure/` is still an empty placeholder.

### Core content model

One edit = one complete page snapshot:

- `Content` — immutable content blob. `data` is canonical text (raw text for text models, canonical JSON for JSON), `sha1` is the dedup key, and `(content_model, sha1)` is unique.
- `Revision` — one edit. `id` is the global MediaWiki-compatible revid; `page_rev_number` is the per-page sequence; `slug` is `p{page_id}-r{number}`.
- `RevisionSlot` — a named role in a revision: `main` or `properties`. Every revision has exactly one of each; the service enforces this.
- `Page` — namespace, `current_revision`, `revision_count`, `redirect_target`, deletion/suppression flags. There is no `current_title`, `current_property_revision` or protection JSON.
- `PageProtection` — current structured level per `(page, action)` with optional expiry.
- `ProtectionLog` — append-only protection level/expiry changes.
- `ParagraphLock` — exclusive paragraph editing lock, content-anchored (base revid + paragraph sha1), TTL-capped.
- `MergeProposal` / `MergeProposalItem` — auto-generated paragraph merge results (pending/applied/rejected/withdrawn) with per-paragraph review decisions.
- `OutboxEvent` — transactional outbox row (`revision.created`/`revision.deleted`/`revision.restored`) with a versioned envelope delivered by `relay_outbox`.
- `TitleBinding` — rebuildable projection of `properties.titles` with release history. Rows are never deleted; active means `released_at IS NULL`.
- `property.CategoryBinding` — the same projection pattern for `properties.categories`.
- `SiteConfig` — singleton hosting site-level permissions and `anonymous_read`.

Read path: title → normalized key → active `TitleBinding` → page → redirect/alias resolution. Revision path: revid or slug → revision → slots → content.

### Services and write path

All writes go through `apps/core/services/` inside `transaction.atomic()`; signals do not write domain state.

- `content.py` — canonicalization, SHA-1 dedup, property validation.
- `revisions.py` — `create_revision`, `get_revision_state`, `resolve_revision`.
- `pages.py` — `create_page`, `edit_page`, `delete_page`, `restore_page`, `suppress_revision`.
- `protection.py` — `protect_page` (also re-exported from `pages`).
- `titles.py` — `sync_title_bindings`, `resolve_title`, `rebuild_title_bindings`.
- `links.py` — `sync_link_bindings`, `rebuild_link_bindings` (link graph and external links, ADR 0016).
- `moves.py` — `move_page` (rename, redirect, swap).
- `parser.py` — the parser boundary: `parse_wikitext()` dispatches to the engine registered by `apps.parser` (ADR 0011).
- `paragraphs.py` — pure paragraph segmentation + diff3 merge; `locks.py` — paragraph locks; `proposals.py` — paragraph edit submission, review and application (ADR 0013).
- `apps/property/services/categories.py` — `sync_category_bindings`, registered into the `apps/core/projections.py` registry at startup; `rebuild_category_bindings`.

Edits, moves, deletes, restores and protection changes require `base_revid`; a mismatch raises `EditConflict` and rolls back. Unchanged slots reuse the current `Content` row, so property edits do not duplicate text.

### Titles

Titles live in the `properties` slot:

```json
{"schema": 1, "titles": {"primary": "Main Page", "aliases": ["Home"]}}
```

- Primary drives the canonical URL and heading; aliases resolve and should 301 to the primary.
- Removing an alias releases its `TitleBinding`; history remains queryable.
- Ordinary edits never steal an active title; use `move_page` for rename/swap.
- Normalization is Python-side in `apps/core/titles.py`: NFC, underscore/space folding, whitespace collapse, first-letter case, `casefold()` uniqueness key, 255-char/byte limit.

### Protection and blocks

- `PageProtection` has one row per `(page, action)`; `expires_at=None` means indefinite. `Page.protection_level(action)` returns the active level or `open`.
- `protect_page()` validates actions/levels, requires `core.protect_page`, checks `base_revid`, updates rows and appends `ProtectionLog` entries atomically.
- `user.Block` is append-only history: target, issuer, reason, start/expiry, lift fields, autoblock/no-create. `Block.active_for(user)` derives active state; `WikiUser.is_currently_blocked` uses it.
- `block_user()` / `unblock_user()` require `user.block_user` / `user.unblock_user`; blocking yourself, a deleted user, or with a past expiry raises `InvalidBlock`.
- API: `POST /api/v1/users/{id}/block`, `/unblock`, `GET /api/v1/users/{id}/blocks/`.

### Permissions and groups

Permissions are attached to the model they govern:

| Model | Permissions |
| --- | --- |
| `core.SiteConfig` | `read`, `edit_interface`, `edit_content_model`, `import_data`, `export_data` |
| `core.Page` | `edit_page`, `move_page`, `protect_page`, `suppress_page`, `patrol_revision`, `autopatrol_revision` |
| `file.File` | `upload_file`, `move_file` |
| `user.WikiUser` | `block_user`, `unblock_user`, `change_user_rights`, `send_email`, `bot` |

Django's built-in `delete_page`/`delete_file`/`view_*` permissions are also used. `apps/user/groups.py` seeds groups via a `post_migrate` receiver and the `seed_groups` command. Never seed groups from a migration.

Object-level checks live in `apps/core/permissions.py` (`can()` / `require()`), combining global permissions, account state, blocks, page protection and `SiteConfig.anonymous_read`. Services call `require()`; DRF permission classes call `can()` for early rejection. Pages in the `MediaWiki` namespace additionally require `core.edit_interface` for every modifying action; `create_page` checks it before the row exists.

## Interface messages and plugins

- UI text renders through `{% ui "key" %}` (`apps.interface`). The key is the English source string by default, so gettext msgids and catalogues keep working; `MediaWiki:<key>` overrides the site default and `MediaWiki:<key>/<lang>` overrides one language. `{% ui "key" "Default" name=value %}` supports dotted stable keys and parameters. Form labels use `ui_lazy`.
- `InterfaceMessage` is a rebuildable projection synced inside the revision transaction; `rebuild_interface_messages --check` verifies it. `extract_interface_messages --check` keeps `apps/interface/contracts/messages.json` in sync with templates.
- `MediaWiki:Common.css`/`Common.js` are injected into `base.html`; `Special:AllMessages` (`/special/all-messages/`) lists keys and overrides.
- `common/hooks.py` declares typed action/filter/first contracts; `apps.extension.plugins` provides `Plugin`, `@hookimpl`, `PluginAPI`, entry-point discovery and `DJANKI_PLUGINS`/`DJANKI_PLUGIN_DISABLED`/`DJANKI_PLUGIN_ENTRY_POINTS`/`DJANKI_PLUGIN_STRICT`. The legacy `apps.core.hooks.register_hook` API delegates to the same registry. `manage.py plugins` introspects it.

### API

- DRF with `/api/v1/`, `/api/schema/`, `/api/docs/`.
- Session + first-party token authentication (`Authorization: Token`); API tokens have
  expiry, last-used tracking, rotation and revocation at `/api/v1/tokens/`; anonymous
  reads follow `SiteConfig.anonymous_read`.
- Error envelope: `{"error": {"code", "message", "details"}}`.
- `base_revid` is mandatory for mutations; conflicts return `409`.
- See `docs/apps/api/index.md` for endpoints.

### Property categories

Categories are a rebuildable projection of `properties.categories` (a list of category
titles). `CategoryBinding` keeps release history and allows many pages per category.
`sync_category_bindings` runs inside `create_revision`; deleting a page releases
bindings and restoring resynchronizes them. Rebuild with
`uv run python manage.py rebuild_category_bindings [--check]`.

The old `Category`/`CategoryLog` raw-ID tables were removed.

## Conventions

- **Architecture docs are mandatory.** `docs/index.md` states: any code you write must be documented in the matching file under `docs/` (arch in `docs/arch/`, per-app in `docs/apps/<app>/index.md`, routes in `docs/routes/index.md`), and every function must have a docstring. Treat this as a hard repo rule, not a suggestion.
- ADRs live in `docs/arch/decisions/`; add one for material architecture changes.
- `docs/arch/apps.md` is the canonical app-responsibility map; keep it current.
- `README.md` only points at `docs/`; put substantive documentation there.
- Formatting/lint is ruff + black at line length 100. Migrations are generated by Django and also formatted.
- **Type safety is enforced.** `mypy apps config` must pass (django-stubs + DRF stubs). Annotate public services, narrow nullable model pointers with local variables, and add targeted `# type: ignore[code]` only with a reason. See `docs/development/type-safety.md`.
- CI (`.github/workflows/ci.yml`) runs ruff, black, Django checks, migration drift, mypy and pytest with pytest-cov at 85% on SQLite (3.12/3.13) plus a PostgreSQL job. Local hooks are in `.pre-commit-config.yaml`.
- Shared test factories live in `tests/factories.py` (`make_user`, `make_page`, `make_revision`); query-count regression budgets live in `tests/test_performance.py` — recalibrate the constants deliberately, never to silence an N+1.
- Comments/some verbose names are mixed Chinese/English; timezone is `Asia/Shanghai` with `USE_TZ=True`.

## Current gaps / gotchas

- **Sessions are tracked, not just stored.** `UserSession` projects each device;
  `SessionSecurityMiddleware` enforces idle/absolute lifetimes, adopts pre-tracking
  sessions, and `revoke_*` deletes the Django session row. Private `AuthEvent` rows
  drive throttling and the preferences activity list and are never exposed through
  `/api/v1/operations/`. API tokens are `user.ApiToken` (not
  `rest_framework.authtoken`); the legacy table may still exist on upgraded databases
  and is safe to drop manually after verifying migration. See ADR 0024.
- **Migration reset already happened.** The old `core` migrations and the user group-seeding migrations were deleted and regenerated. A local pre-refactor `db.sqlite3` is incompatible: delete it and run `migrate` again. Do not use `--fake`.
- `db.sqlite3` is gitignored; `DJANGO_DB_PATH` points tests/CI at a temporary SQLite file.
- SQLite `select_for_update()` is a no-op. Unique constraints are the correctness backstop; the PostgreSQL CI job exercises real row locking.
- Content is stored as canonical text, not `JSONField`. Do not rely on ORM JSON key lookups; use projections (`TitleBinding`, `CategoryBinding`).
- Autoblocks derived from user blocks are implemented; soft edit-only IP blocks remain a follow-up (ADR 0012). The `/special/` block list requires `user.block_user`.
- Protection has no expiry notifications or dedicated log-search UI yet; cascading protection is implemented through template bindings (ADR 0009).
- The web UI applies template transclusion and renders headings, internal links, lists and emphasis through the render-v1 contract; linked uploaded files render through an image map, including thumbnails and numeric widths. History, revision permalinks, revision diffs (`?diff=prev&oldid=`), recent changes and search are available under `/history/{title}`, `/r/{lookup}`, `/recent-changes/` and `/search/`; MediaWiki compatibility also accepts `/wiki/{title}?action=edit|history|watch`. The parser is deliberately small (redirect/link/template/section/category/image extraction plus render-v1 HTML) and is pinned by engine-neutral contracts in `docs/contracts/`; the Rust service in `services/parser` serves `POST /internal/v1/parse` and Django switches to it via `DJANKI_PARSER_SERVICE_URL`. Search scale and non-numeric image sizing are operational items; the remaining Scribunto libraries, tracking categories and non-class/id table attributes are deferred future goals (`docs/todo.md`). Template transclusion supports include directives and nested defaults, and `{{#invoke:Module|fn}}` runs sandboxed Lua through the optional `lupa` extra (ADR 0025); without it modules render empty text and `manage.py check` warns.
- `LinkBinding`/`ExternalLinkBinding` are written inside the revision transaction and resolved against active `TitleBinding` rows; run `rebuild_link_bindings --check` after title-history surgery. The `/special/` suite is declarative (`apps/special/services/catalog/`) and applies `visible_pages` filters plus optional `required_action` permissions.
- Interface messages cover template text and form labels; plural `{% blocktranslate %}` strings, `MediaWiki:Sidebar`, per-message protection defaults and a gadget registry remain follow-ups (ADR 0019). Plugin code is trusted in-process code: no sandbox and no runtime installation (ADR 0020).
- A prioritized historical defect list and status update lives in `docs/todo.md`; development guides live in `docs/development/`.
