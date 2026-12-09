# Session, device and credential lifecycle design

- Date: 2026-12-09
- Status: approved for planning
- Related: ADR 0024 (this design), `docs/apps/user/index.md`, `docs/apps/webui/index.md`,
  `docs/apps/api/index.md`, `docs/arch/mw-feature-survey.md`

## 1. Intent

Djanki targets a public, modern MediaWiki-class wiki. Today sign-in is plain Django
defaults: every session is a 14-day persistent cookie with no "remember me" choice, no
idle timeout, no device visibility, no revocation UI, and API tokens never expire.
The goal is a first-class session and credential lifecycle: two login tiers, explicit
idle and absolute lifetimes, per-device visibility and revocation, credential
revocation tied to account events, expiring API tokens, and an auditable record of
sign-in activity — all without weakening MediaWiki compatibility or adding new runtime
dependencies.

This is a public-internet deployment, so defaults favour the tighter lifetimes listed
in §8.14. Every value is configurable.

## 2. Goals

1. Two login tiers: "keep me signed in" (persistent) and the default browser session.
2. Explicit, server-enforced idle and absolute lifetimes for both tiers.
3. Sliding idle renewal without a session write on every request.
4. One first-class record per signed-in device (browser/OS label, IP, created, last
   seen, remember flag, revocation state), visible to its owner.
5. Revoke one device, revoke all other devices, and revoke everything from a
   preferences page; revocation takes effect on the next request.
6. Account-event linkage: password change revokes other sessions, password reset
   revokes sessions and API tokens, soft deletion revokes everything.
7. API token lifecycle: expiry, last-used tracking, individual revocation, rotation,
   self-service UI and REST endpoints; replace `rest_framework.authtoken`.
8. Bot password self-service UI with expiry, last-used and revocation (model and
   services already exist).
9. Append-only, owner-scoped auth audit events (login success/failure, logout,
   revocations, token events) in a private `AuthEvent` store, plus a "recent sign-in
   activity" view for the account owner. Auth events must never enter the publicly
   readable `special.OperationLog` API.
10. Lightweight brute-force throttling on sign-in and password-reset requests.
11. Optional new-device sign-in email notification.
12. All new UI text through `{% ui %}` / gettext, with zh_Hans catalogue entries.

## 3. Non-goals

- Passkeys/WebAuthn, TOTP/2FA, SAML/OIDC login, risk scoring, step-up auth (separate
  identity-provider project; 2FA remains out of scope per the feature survey).
- Central/global accounts (CentralAuth parity).
- Refresh-token OAuth for Djanki itself; OAuth2 introspection stays the only bearer
  integration.
- Login session data portability between Django and a non-Django front end.
- Replacing Django's session framework or auth pipeline.

## 4. Anti-goals

- Silently logging a user out mid-edit with no explanation (expiry responses should
  be graceful and the UI states the policy).
- Blocking a new device because a device cap is reached; evict the least-recently-used
  session instead.
- Storing raw session keys in logs or exposing another user's IP/device metadata.
- Breaking `Authorization: Token` clients or MediaWiki bot-password clients.
- Per-request database writes for last-seen tracking.

## 5. Constraints

- Python >= 3.12, Django >= 6.0, SQLite (dev/test/CI) and PostgreSQL (prod/CI).
- SQLite `select_for_update()` is a no-op; unique constraints are the backstop.
- Sessions are DB-backed (`django.contrib.sessions` default backend); no cache is
  configured, so no cache-backed revocation.
- `mypy apps config` must pass; ruff/black at 100 columns.
- Every function gets a docstring; architecture docs are mandatory.
- No new dependency for user-agent parsing; a small documented heuristic is used.
- Public API is `/api/v1/`; OpenAPI is generated from DRF.
- `rest_framework.authtoken` currently provides the token table and model; removing
  it from `INSTALLED_APPS` must not break existing databases (guarded migration).

## 6. Current state (survey)

- `LoginForm` has no remember field (`apps/webui/forms.py:242`).
- `login_view` calls `login()` with no `set_expiry()` (`apps/webui/views/accounts.py:37`).
- No `SESSION_*` settings exist; Django defaults apply (14 days, persistent, no idle
  timeout, `HttpOnly=True`, `SameSite=Lax`, `Secure` only in prod).
- Django sessions are independent per device; there is no session list or revocation.
- Password change calls `update_session_auth_hash` (current session survives; Django's
  auth hash check invalidates the rest lazily) (`apps/webui/views/users.py:261`).
- Password reset does not touch sessions or tokens (`apps/webui/views/users.py:332`).
- Soft-deleted accounts are logged out by `DeletedUserMiddleware`
  (`apps/user/middleware.py:84`).
- `TrackingTokenAuthentication` accepts a `rest_framework.authtoken.Token` forever;
  tokens are one per user and cannot be revoked except by DB deletion
  (`apps/user/authentication.py:34`).
- `BotCredential` already has expiry/revocation/last-used but no UI; self-service is
  blocked because `create_bot_credential` requires `change_user_rights`
  (`apps/user/services/credentials.py:16`).
- `special.OperationLog` is a generic append-only log (event, target, actor, details,
  created_at), but it is **public**: `/api/v1/operations/` allows anonymous reads when
  `SiteConfig.anonymous_read` is true and serializes `details`, and the special-page
  history uses the same visibility. It therefore cannot hold IP/user-agent/device data;
  auth auditing needs a separate private store (§8.11).

## 7. Approaches considered

**A. MediaWiki parity only.** Add a remember checkbox; remembered sessions get a
180-day cookie, unchecked sessions get a browser-session cookie. Keep Django sessions
untouched. Pros: smallest, closest to MediaWiki semantics. Cons: no idle timeout, no
device visibility or revocation, token problem remains, no audit. Rejected: does not
meet the request's breadth.

**B. First-class session lifecycle (chosen).** Keep Django's session framework and
auth pipeline as the authority, and add a `UserSession` metadata table keyed by
`session_key`, a session security middleware, a two-tier lifetime model, device
management UI, credential lifecycle (API tokens replacing authtoken, bot-password UI),
audit events, throttling and notifications. Pros: production-grade observability and
revocation; no new dependencies; compatible with the existing auth pipeline and tests.
Cons: new models, middleware, several views/templates, and a token migration.

**C. Identity-provider grade.** B plus passkeys, 2FA, risk scoring and step-up
authentication. Pros: most advanced. Cons: a separate project; new dependencies and
credential-recovery flows; explicitly out of scope today. Deferred.

## 8. Design

### 8.1 Lifetime model

Two tiers chosen at sign-in:

| Tier | Cookie | Idle timeout | Absolute lifetime |
| --- | --- | --- | --- |
| Default (remember unchecked) | session cookie (`set_expiry(0)`) | 12 hours | 24 hours |
| Remembered (checked) | persistent, `set_expiry(90 days)` | 30 days | 90 days |

- Idle and absolute limits are enforced server-side by middleware for both tiers, so a
  restored browser session or a copied cookie cannot outlive policy.
- Idle time is measured from the last tracked request. Renewal is implicit: activity
  moves the idle deadline forward; the absolute deadline never moves.
- Remembered cookie expiry equals the absolute deadline. When the cookie dies, the
  session is gone even if idle time remains.
- All values come from settings (§8.14), not constants in views.

### 8.2 `UserSession` model (`apps/user/models/session.py`)

One row per signed-in browser session:

- `session_key` — `CharField(max_length=40, unique=True)`; matches
  `request.session.session_key`. Never rendered in full; the owner UI identifies the
  current row by comparing keys server-side.
- `user` — FK `WikiUser`, `CASCADE`, `related_name="wiki_sessions"`.
- `remember` — boolean.
- `user_agent` — `CharField(max_length=512, blank=True)` (truncated).
- `device` — `CharField(max_length=120)`; derived label ("Chrome on macOS").
- `ip_address` — `GenericIPAddressField(null=True, blank=True)`, validated like
  `client_ip()` output.
- `created_at` (auto_now_add), `last_seen_at`, `expires_at` (absolute deadline).
- `revoked_at`, `revoked_reason` (blank).
- Meta: `ordering = ["-last_seen_at"]`; index on `(user, revoked_at, -last_seen_at)`.
- Property `is_active` = not revoked and `expires_at > now`.

`last_seen_at` is written at most once per `DJANKI_SESSION_TOUCH_SECONDS` (default 300)
via `queryset.update(last_seen_at=...)`, never per request conceptually.

### 8.3 Session data keys

After a successful login the session carries:

- `_us_created` (ISO timestamp), `_us_last_seen` (ISO timestamp), `_us_remember` (bool).

These let the middleware enforce idle/absolute limits with **no per-request query**:
the session row in the DB is already loaded by `SessionMiddleware`. Revocation remains
authoritative through deletion of the Django session row, because a deleted session
never authenticates. The `UserSession` table is the management/audit projection; its
`last_seen_at` may lag by up to one touch interval.

Sessions created before this deploy have no `_us_*` keys. The middleware adopts them on
their first authenticated request: create a `UserSession` row with `remember=False`,
`created_at=now`, `expires_at=now+24h`, and write the keys. Existing users are thus
never logged out by the rollout, and legacy sessions inherit the tighter default tier.

### 8.4 Middleware: `SessionSecurityMiddleware` (`apps/user/middleware.py`)

Registered after `DeletedUserMiddleware` and before `UserTimezoneMiddleware` so it only
sees live accounts and can log out before timezone work.

Per request, when `request.user.is_authenticated`:

1. If `_us_*` keys are missing, adopt the session (§8.3).
2. Compute `idle_deadline = last_seen + tier_idle`, `absolute_deadline = created + tier_absolute`.
3. If `now > idle_deadline` or `now > absolute_deadline` or `expires_at` passed:
   `logout(request)`, mark the `UserSession` row revoked with reason `"idle_timeout"` /
   `"expired"`, record an `auth.session_expired` event, continue as anonymous.
4. Else if `now - last_seen >= touch interval`: refresh `_us_last_seen`, set
   `request.session.modified = True` (a bounded session write, at most once per touch
   interval), and `UserSession.objects.filter(session_key=...).update(last_seen_at=now)`.

The middleware must not break anonymous requests, API requests authenticated by token
(no session), or requests where the session store row is already gone.

### 8.5 Starting a session: `begin_session(request, remember)` (`apps/user/services/sessions.py`)

Called by `login_view` and `register_view` after `login()`; also callable by future
login paths. It:

1. Requires an authenticated `request.user` and `request.session.session_key`.
2. Computes the absolute deadline by tier and calls `request.session.set_expiry(...)`
   (`0` for the browser-session tier, absolute seconds for remembered).
3. **Before writing anything**, computes `is_new_device` from `AuthEvent` history
   (§8.8) so the current sign-in cannot mask itself.
4. Writes `_us_created`, `_us_last_seen`, `_us_remember`.
5. Creates the `UserSession` row with `device=describe_device(ua)`, `ip_address` from
   `client_ip()`, truncated `user_agent`, `remember`, `expires_at`.
6. Enforces `DJANKI_MAX_SESSIONS_PER_USER` if non-zero: while active rows exceed the
   cap, revoke the least-recently-seen session that is not the current one, with reason
   `"device_limit"`. New sign-in is never refused.
7. Records `auth.login`, then conditionally notifies the new device (§8.8).

Django's `login()` already flushes the anonymous session and cycles the key for a user
switch, which is the fixation protection; add a regression test rather than a second
mechanism.

### 8.6 Revocation services (`apps/user/services/sessions.py`)

- `revoke_session(session, *, actor, reason)`: delete the matching
  `django.contrib.sessions.models.Session` row, set `revoked_at`/`revoked_reason`,
  record `auth.session_revoked`. If it is the caller's current session, also
  `logout(request)`.
- `rekey_session(old_key, new_key)`: move a `UserSession` row to the rotated key. Needed
  because `update_session_auth_hash()` calls `cycle_key()`, which creates a new Django
  session key and deletes the old row while retaining session data.
- `revoke_all_sessions(user, *, except_key=None, actor, reason)`: delete matching
  Django session rows and mark every active `UserSession`; used by "sign out
  everywhere", password change and password reset.
- `list_active_sessions(user)`: active rows ordered by `-last_seen_at`; annotate
  `is_current` in the view by key comparison, never expose keys.
- `prune_user_sessions(before=...)`: management command `prune_user_sessions` deletes
  rows expired/revoked for more than 30 days; Django's `clearsessions` remains the
  canonical expired-session cleanup.

Password-change sequence (the current session survives, everything else goes):

1. `old_key = request.session.session_key`
2. `user.set_password(...)`; `user.save(update_fields=["password"])`
3. `update_session_auth_hash(request, user)` — Django cycles the key
4. `rekey_session(old_key, request.session.session_key)`
5. `revoke_all_sessions(user, except_key=request.session.session_key,
   reason="password_changed")`

Steps 3–5 run in one service (`on_password_changed(request, user)`) so a future caller
cannot get the order wrong; a regression test asserts the current device survives and
its `UserSession` row points at the new key.

Linkage rules:

| Event | Sessions | API tokens | Bot passwords |
| --- | --- | --- | --- |
| Sign out (current) | revoke current | keep | keep |
| Sign out everywhere | revoke all | keep by default; the UI checkbox also revokes them | optional checkbox |
| Password change (in-app) | revoke all others, keep current (`update_session_auth_hash`) | keep (bot compatibility) | keep (MediaWiki semantics) |
| Password reset (email flow) | revoke all | revoke all with reason `"password_reset"` | keep |
| Account soft deletion | revoke all | revoke all | revoke all |
| Block | keep sessions unless `DJANKI_REVOKE_SESSIONS_ON_BLOCK=True` | keep | keep |

Rationale for keeping tokens on a normal password change: MediaWiki bot passwords are
intentionally independent of the account password, and API automation must not break on
every password rotation. Password reset is a recovery action and revokes first-party
API tokens. The "sign out everywhere" UI exposes explicit checkboxes for users who want
a full credential purge.

### 8.7 Account-event integration

- `apps/webui/views/users.py` password change: call `on_password_changed(request, user)`
  from §8.6, which re-keys the current `UserSession` row and revokes the others.
- `password_reset_confirm_view`: after `set_password`, call
  `revoke_all_sessions(user, reason="password_reset")` and `revoke_all_api_tokens(...)`.
- New `soft_delete_user(user, *, actor, reason)` service in
  `apps/user/services/accounts.py`, requiring `user.change_user_rights`, rejecting
  self-deletion, and idempotent for already-deleted accounts. In one transaction it sets
  `is_deleted=True`, revokes all sessions, API tokens and bot credentials (reasons
  `"account_deleted"`), and records `auth.account_deleted`. A Django admin action calls
  the same service; admin edits never set `is_deleted` directly.
- `block_user` gains an optional `revoke_sessions` argument gated by
  `DJANKI_REVOKE_SESSIONS_ON_BLOCK` (default False), applied after the block is saved.

### 8.8 New-device notification

On `begin_session`, when all hold:

- `DJANKI_LOGIN_NOTIFY_NEW_DEVICE` is True and `email_available()` and the user's email
  is confirmed and `email_allow` is on;
- no `AuthEvent` `auth.login` for this user in the last 30 days with the same
  `(device, ip_address)` pair (checked before the current row/event is written);
- fewer than one notification sent in the last hour (checked via the audit log),

send an email (subject "New sign-in to your wiki account") listing device label, IP,
time and a link to the sessions preferences. Record `auth.new_device_notified`. Failures
are logged, never block sign-in.

### 8.9 API tokens

New model `ApiToken` (`apps/user/models/api_token.py`):

- `key` — `CharField(max_length=64, unique=True)`, generated with
  `secrets.token_hex(32)`; shown once at creation.
- `user` FK, `label` (`max_length=80`), `created_at`, `expires_at`,
  `last_used_at` (null), `revoked_at`, `revoked_reason`, `created_ip`.
- `is_active` = not revoked, `expires_at > now`, user active and not deleted.

`ApiTokenAuthentication` (`apps/user/authentication.py`, replacing
`TrackingTokenAuthentication`):

- Reads `Authorization: Token <key>`; returns `(user, token)` or `None`;
  `authenticate_header` returns `"Token"`.
- Rejects inactive/deleted users, revoked tokens and expired tokens with
  `AuthenticationFailed("Token expired or revoked.")`.
- Updates `last_used_at` at most once per 60 seconds (`update`), records
  `last_used_ip` through `record_last_used_ip`.

Services (`apps/user/services/tokens.py`): `create_api_token(user, label, days, actor)`,
`revoke_api_token(token, actor, reason)`, `rotate_api_token(token, days, actor)` (revoke
then issue with the same label), `revoke_all_api_tokens(user, reason)`. Expiry must be
between 1 and `DJANKI_API_TOKEN_MAX_DAYS`; default `DJANKI_API_TOKEN_DAYS` (180).
Creating a token for oneself needs no extra permission; creating for another account
requires `user.change_user_rights`. Every service records an audit event.

REST endpoints (DRF, session or token auth):

| Endpoint | Methods | Purpose |
| --- | --- | --- |
| `/api/v1/tokens/` | GET, POST | List own tokens; create with `label`, `days` |
| `/api/v1/tokens/{id}/` | DELETE | Revoke own token |
| `/api/v1/tokens/{id}/rotate/` | POST | Revoke and reissue, returning the new key once |

Creation/rotation responses include the plaintext `key` exactly once; list responses
never do. Errors use the existing envelope.

Migration from `rest_framework.authtoken`:

- Add `ApiToken`; migrate existing rows with a `RunPython` guarded by
  `connection.introspection.table_names()` so fresh databases skip it. Select
  `key, user_id, created` with raw SQL (portable), set
  `expires_at = timezone.now() + 180 days` using a literal in the migration (not a
  mutable setting), and label them `"Migrated token"`. A creation-based expiry would
  migrate older tokens as already expired and break clients, so migrated tokens get one
  full lifetime from the migration date; the UI and docs tell owners to rotate or
  reissue before it lapses.
- Remove `rest_framework.authtoken` from `INSTALLED_APPS` and its authentication class
  from `REST_FRAMEWORK`; update `apps/user/middleware.py` (`_has_credentials`) and
  tests. Leave the legacy table in place for existing databases; document an optional
  cleanup SQL in `docs/apps/user/index.md` (never drop it from a migration, because the
  app's migration records remain).

### 8.10 Bot-password UI and self-service

- Extend `create_bot_credential` so `actor == user` is allowed without
  `change_user_rights` (still requiring `user.bot`); other-account provisioning keeps
  the permission check.
- Preferences `section=tokens` lists both API tokens and bot credentials with name,
  created, last used, expiry and status; forms create (secret shown once) and revoke.
  Revoking one's own credential is allowed; revoking another user's requires
  `change_user_rights`.

### 8.11 Audit store: `AuthEvent`

`OperationLog` is publicly readable (§6), so auth events go in a dedicated model
(`apps/user/models/auth_event.py`) that has no public API:

- `event` — `CharField(max_length=48, db_index=True)`; values:
  `auth.login`, `auth.login_failed`, `auth.login_throttled`, `auth.logout`,
  `auth.session_expired`, `auth.session_revoked`, `auth.sessions_revoked`,
  `auth.password_changed`, `auth.password_reset_requested`,
  `auth.password_reset_throttled`, `auth.token_created`, `auth.token_revoked`,
  `auth.token_rotated`, `auth.bot_credential_created`,
  `auth.bot_credential_revoked`, `auth.new_device_notified`, `auth.account_deleted`.
- `user` — FK `WikiUser`, `SET_NULL`, null for failed/unknown identifiers,
  `related_name="auth_events"`.
- `username` — `CharField(max_length=150, blank=True)`; normalized attempted or
  affected username.
- `identifier_hash` — `CharField(max_length=64, db_index=True)`; SHA-256 of the
  casefolded identifier (username or email for reset requests), used for throttle
  counting without scanning raw values.
- `ip_address`, `user_agent` (`max_length=512`, truncated), `device`
  (`max_length=120`).
- `details` — `JSONField(default=dict)`: `remember`, `session_id` (the `UserSession`
  PK, never the key), `token_id`, `reason`. Never token keys, bot secrets or session
  keys.
- `created_at` — `db_index=True`.

Indexes: `(event, identifier_hash, created_at)` for throttle counting and
`(user, -created_at)` for the owner's activity list. No serializer, no operation-log
route, no special-page listing: the only read path is the owner's preferences page
(and Django admin for staff). This closes the IP/device leak the public
`/api/v1/operations/` would otherwise create.

Writes go through `apps/user/services/audit.py::record_auth_event(...)`. Failed-login
and throttle events must never reject a request because auditing failed; revocation
events are written in the same `transaction.atomic()` as the revocation itself. The
preferences sessions page shows the owner's last 20 events (time, device, IP, result).

### 8.12 Sign-in throttling

Using `AuthEvent` (no cache dependency):

- Count `auth.login_failed` rows with the same `identifier_hash` in the last
  `DJANKI_LOGIN_FAILURE_WINDOW_MINUTES` (15). At `DJANKI_LOGIN_FAILURE_LIMIT` (10),
  reject further attempts for that identifier with the generic form error "Too many
  failed sign-in attempts. Try again later." and record `auth.login_throttled`.
- Record `auth.password_reset_requested` for **every** accepted reset request, including
  identifiers that match no account (with `user=None`), so the state is
  indistinguishable from a real account. The throttle key is
  `sha256(casefold(identifier))`, covering both username and email lookups. Above
  `DJANKI_PASSWORD_RESET_HOURLY_LIMIT` (5) per identifier in the last hour, skip sending
  and record `auth.password_reset_throttled`, but still render the same "if the account
  exists, a message was sent" page.
- Per-IP throttling is documented as gateway work; the in-app throttle deliberately
  keys on the identifier to avoid punishing shared NAT addresses.

### 8.13 UI

Routes (all under the signed-in preferences area; see `docs/routes/index.md`):

- `GET/POST /preferences/?section=sessions`
  - Current-policy summary ("Signed in on this device until … / idle timeout …").
  - Active device table: device label, IP, signed in, last active, "This device"
    badge, revoke button per row; "Sign out all other sessions" button; optional
    "Also revoke API tokens and bot passwords" checkbox.
  - Recent sign-in activity: last 20 audit events with result chips.
- `GET/POST /preferences/?section=tokens`
  - API token table: label, created, expires, last used, status, rotate/revoke.
  - Create form: label + expiry select (30/90/180/365 days, capped by setting).
  - Secret-shown-once confirmation panel with copy affordance (no JS dependency; a
    readonly input).
  - Bot password table and create/revoke forms.
- Sign-in page: "Keep me signed in on this device" checkbox with helper text
  describing the two tiers, unchecked by default. The form field is `remember`
  (boolean, optional).
- `PREFERENCES_SECTIONS` grows to `("profile", "recent-changes", "watchlist",
  "email", "password", "sessions", "tokens")`; navigation and the preferences template
  render the new sections. All strings via `{% ui %}` / `gettext`.
- 405/CSRF rules match the existing views: state changes are POST-only.

### 8.14 Configuration (`config/settings/base.py`)

Read with a small `_env_int(name, default)` helper so deployment can override:

| Setting | Default | Meaning |
| --- | --- | --- |
| `DJANKI_SESSION_IDLE_HOURS` | 12 | Default-tier idle timeout |
| `DJANKI_SESSION_ABSOLUTE_HOURS` | 24 | Default-tier absolute lifetime |
| `DJANKI_REMEMBER_IDLE_DAYS` | 30 | Remembered-tier idle timeout |
| `DJANKI_REMEMBER_ABSOLUTE_DAYS` | 90 | Remembered-tier absolute lifetime |
| `DJANKI_SESSION_TOUCH_SECONDS` | 300 | Minimum interval between last-seen writes |
| `DJANKI_MAX_SESSIONS_PER_USER` | 0 | 0 = unlimited; otherwise evicts least-recent |
| `DJANKI_API_TOKEN_DAYS` | 180 | Default token lifetime |
| `DJANKI_API_TOKEN_MAX_DAYS` | 365 | Hard cap for requested lifetimes |
| `DJANKI_LOGIN_FAILURE_LIMIT` | 10 | Failures before throttling |
| `DJANKI_LOGIN_FAILURE_WINDOW_MINUTES` | 15 | Failure window |
| `DJANKI_PASSWORD_RESET_HOURLY_LIMIT` | 5 | Reset requests per identifier per hour |
| `DJANKI_LOGIN_NOTIFY_NEW_DEVICE` | True | New-device email notifications |
| `DJANKI_REVOKE_SESSIONS_ON_BLOCK` | False | Block-time session revocation |

Cookie hardening in `base.py`: keep Django's default cookie name `sessionid` so the
deploy does not invalidate every browser cookie (this keeps the legacy-adoption path in
§8.3 load-bearing); set explicit `SESSION_COOKIE_HTTPONLY = True`,
`SESSION_COOKIE_SAMESITE = "Lax"`, and `SESSION_COOKIE_AGE = 90 * 86400` as a fallback
for paths that never call `set_expiry`; prod keeps `SESSION_COOKIE_SECURE = True` and
`CSRF_COOKIE_SECURE = True`. CSRF cookie stays default (not HttpOnly).

### 8.15 MediaWiki compatibility

- Keep DRF's `Token` scheme and the existing `Bot <credential-id>:<secret>` scheme.
- Remembered lifetime is 90 days vs MediaWiki's typical 180; this is deliberate for a
  public deployment and configurable. Document the divergence in the feature survey.
- MediaWiki's "remember me" is a login-time choice, matching the new checkbox.
- `/wiki/{title}?action=...` compatibility and API routes are unchanged.
- Bot passwords remain independent of the account password, as in MediaWiki.

### 8.16 Security properties

- Session fixation: Django's `login()` cycles/flushes; covered by a regression test.
- Idle/absolute expiry is server-enforced, independent of cookie flags.
- Revocation deletes the authoritative session row; a stale cookie cannot authenticate.
- Cookies: `HttpOnly`, `SameSite=Lax`, `Secure` in prod; no tokens in logs or URLs.
- Login and reset responses do not reveal account existence; throttling messages are
  generic.
- Only the account owner sees their device list; `Special:UserRights`/admin views do
  not expose other users' session keys or full IPs beyond existing policy.
- Token secrets are stored as the token key itself (DRF convention, 64 hex random);
  they are high-entropy and compared with constant-time string equality via the DB
  index. Bot secrets remain hashed.
- Audit writes never include full session keys or token secrets.

## 9. Parts decided (calls made here, reviewable)

- Own `UserSession` projection plus Django sessions as authority, rather than a custom
  session backend or custom auth pipeline.
- Idle/absolute timestamps kept in session data to avoid a per-request SELECT.
- `ApiToken` replaces `rest_framework.authtoken`; legacy rows are migrated and the old
  table is left for manual cleanup.
- Tokens survive a normal password change but not a password reset; bot passwords
  survive both, matching MediaWiki intent.
- Device cap is unlimited by default; when configured, eviction is least-recent and
  never blocks sign-in.
- Throttling keys on username, not IP, to protect shared NATs; per-IP limits are
  gateway work.
- New-device email is opt-out at deploy level, requires a confirmed address and the
  user's email preference.
- Auth audit uses a private `AuthEvent` table, not the publicly readable
  `OperationLog`.
- The session cookie keeps its default name so existing sessions survive the deploy;
  the legacy-adoption path is therefore part of the release, not a fallback.
- Migrated API tokens receive a full 180-day lifetime from the migration date.
- Password changes re-key the current `UserSession` row after Django's `cycle_key()`.
- User soft deletion is in scope: a transactional `soft_delete_user` service plus an
  admin action, so the "deletion revokes everything" rule has a real write path.

## 10. Left to the builder

- Exact UA-to-device heuristic vocabulary and fallback labels.
- Form field widgets/layout details inside the existing design system.
- Whether the sessions/tokens pages become their own routes if the preferences template
  becomes unwieldy; the preference-section entry points are fixed.
- Admin action wording and whether a future user-management page exposes deletion; the
  service signature and permission rule are fixed.
- Email template wording and localization keys (subject/body), following the existing
  email service conventions.
- Whether `auth.login_failed` writes are synchronous with the response or deferred;
  both acceptable as long as they never block sign-in.
- Migration file ordering/squash details.

## 11. Testing plan

- Unit: lifetime computation and settings parsing; `begin_session` row fields and
  expiry; middleware idle/absolute expiry and touch throttling (freezegun or patched
  `timezone.now`); adoption of legacy sessions; max-session eviction; revocation
  deleting the Django session row; `describe_device`.
- Auth: token authentication rejects expired/revoked/deleted-user tokens; accepts valid
  and updates `last_used_at` at most once per minute; migration copies legacy rows.
- Views: login remembers/unremembered cookie expiry; remember field default; sessions
  page lists only own rows and marks the current one; revoke one/all; tokens page
  creates (secret once), rotates and revokes; bot password self-service allowed,
  cross-user still permission-gated.
- Account events: password change revokes other sessions but not the current one;
  password reset revokes all sessions and API tokens; `soft_delete_user` revokes
  sessions, API tokens and bot credentials, is idempotent, rejects self-deletion, and
  requires `user.change_user_rights` (admin action covered too).
- Audit: login/failure/throttle/revocation events written to `AuthEvent` with expected
  fields; no secrets stored; `AuthEvent` is absent from `/api/v1/operations/` and the
  special-page history; failed sign-ins cannot make `OperationLog` rows.
- Password change: the current `UserSession` row follows the rotated key; the old key
  no longer exists in the Django session table.
- Reset throttling: unknown identifiers produce the same page and a
  `password_reset_requested` row, and the limit is reached from accepted requests.
- Throttling: limit triggers a generic error and `auth.login_throttled`.
- Compatibility: `Authorization: Token` and `Bot` schemes still work; legacy
  `/wiki/...?action=` routes unaffected.
- Performance: `tests/test_performance.py` budgets for the preferences sessions/tokens
  pages; no per-request session writes beyond the touch interval.
- Full `pytest`, fresh-database migrate/seed verification, ruff/black/mypy, Django
  checks, `extract_interface_messages --check`, `rebuild_interface_messages --check`,
  `msgfmt --check`.

## 12. Documentation and rollout

- ADR `docs/arch/decisions/0024-session-and-credential-lifecycle.md` and its index.
- Update `docs/apps/user/index.md` (sessions, throttling, tokens, bot self-service,
  `soft_delete_user` and its admin action),
  `docs/apps/webui/index.md` (preferences sections, login form), `docs/apps/api/index.md`
  (token endpoints, auth schemes), `docs/routes/index.md`, and the zh_Hans mirrors that
  exist.
- Update `docs/arch/mw-feature-survey.md`: remember me, session management, bot
  password UI move from gap/partial to implemented, with lifetime divergences noted.
- Update `CLAUDE.md` "Current gaps / gotchas" to reflect the new session model and the
  legacy authtoken table note.
- Rollout order: models + migration → services + middleware → login/remember + views →
  API token endpoints → UI/templates → docs/i18n. Legacy sessions are adopted lazily;
  no forced logout on deploy.
- Ops: run `prune_user_sessions` alongside `clearsessions`; document the optional SQL
  to drop `authtoken_token` after verifying migration.
