# User and User-Rights Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Djanki's complete user and user-rights surface: preferences, password reset, email confirmation, email-to-user, contributions and profile pages, group grants with expiry and audit, autoconfirmed promotion, patrol, block/unblock forms, and the recent-changes completion that depends on user identity and preferences.

**Architecture:** Add typed `UserPreferences` and append-only `GroupGrant` models to `apps.user`; derive current group membership from active grants and sync it on change/login/command. Add two revision patrol flags in `apps.core`. Render account pages and the new special pages in `apps.webui`; expose the same operations through DRF and the MediaWiki adapter. Recent changes stays a query over `Revision`.

**Tech Stack:** Django 6, DRF, pytest, mypy, ruff/black, Django email backend, gettext.

**Spec:** `docs/superpowers/specs/2026-12-06-user-rights-module-design.md`
**Survey:** `docs/arch/mw-feature-survey.md`

## Global Constraints

- Python >= 3.12, Django >= 6.0.3; line length 100; `ruff check .`, `black .`,
  `mypy apps config`, `uv run pytest` with the 85% coverage gate.
- Every function has a docstring; code changes update the matching file under
  `docs/` in the same task.
- Every mutation goes through a service inside `transaction.atomic()`.
- No `apps.core` import of `apps.user` at module import time.
- No new JSON columns; preferences and grants use typed fields.
- SQLite and PostgreSQL behave identically.
- Email is optional: tests use the locmem backend; a wiki without SMTP still works.

## Review Focus

- Group sync must never remove a group the user holds outside the grant service.
- Expired grants must stop granting permissions without requiring a request-time
  query on every page.
- `no-create` must reject registration for both hard and soft IP blocks.
- Password reset must not reveal whether a username or address exists.
- Email confirmation must replace the old address only after the token is used.
- Recent-changes filters must never leak deleted or suppressed revisions.
- Patrol must not let a blocked or unprivileged user change state.

---

### Task 1: Preferences model, service and migration

**Files:**
- Create: `apps/user/models/preferences.py`
- Modify: `apps/user/models/__init__.py`, `apps/user/admin.py`
- Create: `apps/user/services/preferences.py`
- Create: `apps/user/migrations/0008_userpreferences_groupgrant_email_confirmed.py`
- Test: `apps/user/tests/test_preferences.py`

**Interfaces:**
- Produces: `UserPreferences`, `get_preferences(user)`,
  `update_preferences(user, **fields)`, `recent_changes_defaults(user)`,
  `watchlist_defaults(user)`.

- [ ] Write failing tests for lazy creation, defaults, validation of language,
      timezone and bounded day/limit fields.
- [ ] Add the model and service; register it in the admin.
- [ ] Makemigrations, migrate, run the focused tests.
- [ ] Commit.

### Task 2: Group grants, rights service and commands

**Files:**
- Create: `apps/user/models/group_grant.py`
- Create: `apps/user/services/rights.py`
- Create: `apps/user/management/commands/sync_user_rights.py`
- Modify: `apps/user/models/__init__.py`, `apps/user/apps.py`, `apps/user/admin.py`
- Modify: `apps/core/hooks.py` (add `user.rights_changed`)
- Test: `apps/user/tests/test_rights.py`

**Interfaces:**
- Produces: `GROUP_METADATA`, `grant_group`, `revoke_group`,
  `change_user_groups`, `sync_user_groups`, `expire_group_grants`,
  `user_rights_state`.
- Consumes: `apps.core.permissions.require`, `emit_operation`.

- [ ] Tests: grant adds membership and history; revoke removes it; expiry sync
      removes it at login/command; groups assigned outside the service survive
      sync; self-change and last-bureaucrat removal are refused.
- [ ] Implement the model and service; connect `user_logged_in`.
- [ ] Run focused tests, then the full suite.
- [ ] Commit.

### Task 3: Autoconfirmed promotion and registration `no-create`

**Files:**
- Create: `apps/user/services/autoconfirm.py`
- Modify: `apps/user/apps.py` (register `page.created`/`page.edited` hooks)
- Modify: `apps/user/services/accounts.py`
- Modify: `apps/core/models/site.py` + core migration
- Test: `apps/user/tests/test_autoconfirm.py`, `apps/user/tests/test_accounts.py`

**Interfaces:**
- Produces: `autoconfirm_thresholds()`, `maybe_autoconfirm(user)`.
- `register_user(..., ip=None)` raises `InvalidRegistration` for a `no_create`
  block.

- [ ] Tests: promotion needs both age and count; idempotent; hooks promote after
      an edit; `no_create` hard and soft blocks reject registration.
- [ ] Implement; add `SiteConfig` fields and migration.
- [ ] Run focused tests.
- [ ] Commit.

### Task 4: Patrol

**Files:**
- Modify: `apps/core/models/revision.py`, `apps/core/models/page.py`
- Create: `apps/core/services/patrol.py`
- Modify: `apps/core/services/revisions.py`, `apps/core/permissions.py`,
  `apps/core/hooks.py`, `apps/user/groups.py`
- Create: core migration
- Test: `apps/core/tests/test_patrol.py`

**Interfaces:**
- Produces: `patrol_revision`, `author_is_autopatrolled`,
  `Revision.patrolled*` fields, `Page` permissions `patrol_revision` and
  `autopatrol_revision`.

- [ ] Tests: autopatrolled authors create patrolled revisions; patrol requires the
      permission and is idempotent; blocked users cannot patrol; group seeding
      includes the new right.
- [ ] Implement; generate migrations; update the expected group counts.
- [ ] Run focused tests.
- [ ] Commit.

### Task 5: Email flows

**Files:**
- Create: `apps/user/services/email.py`
- Modify: `config/settings/base.py`, `config/settings/prod.py`, `conftest.py`
- Create: `apps/webui/templates/webui/email_confirm.html`,
  `webui/password_reset.html`, `webui/password_reset_done.html`,
  `webui/password_reset_confirm.html`, `webui/email_user.html`
- Modify: `apps/webui/forms.py`, `apps/webui/views/accounts.py`,
  `apps/webui/urls.py`
- Test: `apps/webui/tests.py`, `apps/user/tests/test_email.py`

**Interfaces:**
- Produces: `send_email_confirmation`, `confirm_email`, `send_password_reset`,
  `send_user_email`, `email_available`.

- [ ] Tests: confirmation changes the address only after the token; password reset
      sends one message and sets a new password; email-to-user respects opt-out,
      confirmation and blocks; reset request does not reveal account existence.
- [ ] Implement services, views, forms, URLs and templates.
- [ ] Run focused tests.
- [ ] Commit.

### Task 6: Preferences web UI

**Files:**
- Modify: `apps/webui/forms.py`, `apps/webui/views/accounts.py`,
  `apps/webui/urls.py`, `apps/webui/templates/webui/base.html`,
  `webui/_site_nav.html`
- Create: `apps/webui/templates/webui/preferences.html`
- Create: `apps/user/middleware.py` (`UserTimezoneMiddleware`)
- Modify: `config/settings/base.py` middleware
- Test: `apps/webui/tests.py`

- [ ] Tests: sections render; profile/RC/watchlist/email updates persist; language
      and timezone set session values; password change requires the old password;
      anonymous access redirects to login.
- [ ] Implement.
- [ ] Run focused tests.
- [ ] Commit.

### Task 7: User rights and block special pages

**Files:**
- Create: `apps/special/views/users.py`
- Modify: `apps/special/services/catalog/users.py`,
  `apps/special/services/catalog/__init__.py`, `apps/webui/views/special.py`,
  `apps/webui/urls.py`
- Create: `apps/webui/templates/webui/special/user_rights.html`,
  `webui/special/group_rights.html`, `webui/special/block.html`,
  `webui/special/unblock.html`
- Modify: `apps/webui/forms.py`
- Test: `apps/special/tests.py`, `apps/webui/tests.py`

- [ ] Tests: user-rights page requires `user.change_user_rights`, adds/removes with
      reason and expiry, and shows the grant log; group-rights matrix is readable;
      block/unblock forms enforce permissions and reject invalid targets.
- [ ] Implement.
- [ ] Run focused tests.
- [ ] Commit.

### Task 8: User profiles and contributions

**Files:**
- Create: `apps/webui/views/users.py`
- Modify: `apps/webui/urls.py`, templates for history, revision, recent changes
- Create: `apps/webui/templates/webui/contributions.html`,
  `webui/contributions_list.html`
- Modify: `apps/special/services/catalog/users.py` (user links)
- Test: `apps/webui/tests.py`

- [ ] Tests: contributions hide deleted/suppressed pages; user page and talk links
      resolve; usernames in history and recent changes link to contributions.
- [ ] Implement.
- [ ] Run focused tests.
- [ ] Commit.

### Task 9: Recent changes completion and feed

**Files:**
- Modify: `apps/webui/views/navigation.py`,
  `apps/webui/templates/webui/recent_changes.html`
- Create: `apps/webui/feeds.py`
- Modify: `apps/webui/urls.py`
- Test: `apps/webui/tests.py`

- [ ] Tests: each filter; byte delta for new/existing revisions; watch emphasis;
      preference defaults; `since=last`; feed returns items; deleted/suppressed
      rows never appear.
- [ ] Implement annotations and the template; add the feed route.
- [ ] Run focused tests.
- [ ] Commit.

### Task 10: REST and MediaWiki parity

**Files:**
- Create: `apps/api/serializers/user_rights.py`,
  `apps/api/views/user_rights.py`, `apps/api/views/preferences.py`,
  `apps/api/views/contributions.py`
- Modify: `apps/api/urls.py`, `apps/api/views/__init__.py`,
  `apps/api/mediawiki/views.py`, `apps/api/mediawiki/parameters.py` (if present)
- Test: `apps/api/tests/test_users.py`, `apps/api/tests/test_mediawiki.py`

- [ ] Tests: rights GET/POST permissions and payloads; preferences GET/PATCH;
      contributions filtering; `meta=userinfo` options/rights; `action=options`,
      `action=userrights`, `action=block`, `action=unblock`, `action=patrol`;
      `list=usercontribs`, `list=blocks`, `list=allusers` filters.
- [ ] Implement.
- [ ] Run focused tests.
- [ ] Commit.

### Task 11: Documentation, i18n and full verification

**Files:**
- Create: `docs/arch/decisions/0018-user-preferences-grants-and-patrol.md`
- Modify: `docs/arch/mw-feature-survey.md` (status after implementation),
  `docs/apps/user/index.md`, `docs/apps/special/index.md`,
  `docs/apps/webui/index.md`, `docs/apps/api/index.md`, `docs/apps/core/index.md`,
  `docs/routes/index.md`, `docs/todo.md`, `docs/arch/index.md` if it lists ADRs,
  `locale/zh_Hans/LC_MESSAGES/django.po`
- Modify: `CLAUDE.md` expected group counts and feature summary.
- Test: full suite.

- [ ] Update documentation and the ADR.
- [ ] Update the gettext catalog with the new msgids.
- [ ] Run `ruff`, `black --check`, `mypy`, `pytest`, migration drift and a fresh
      database check.
- [ ] Commit, push the branch and open the PR.
