# Session and Credential Lifecycle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Django's default sign-in behaviour with two login tiers, server-enforced idle/absolute session lifetimes, per-device visibility and revocation, private auth auditing, throttling, expiring API tokens, and a transactional soft-deletion path.

**Architecture:** Django's session framework and auth pipeline stay authoritative. A `UserSession` projection keyed by `session_key` records device metadata and revocation state; deleting the Django session row revokes the device. Session lifetime timestamps travel in session data, so the middleware enforces policy without a query per request. A private `AuthEvent` table records security events and powers throttling and the owner-facing activity list. `ApiToken` replaces `rest_framework.authtoken` with expiry, last-used tracking, rotation and revocation.

**Tech Stack:** Python 3.12, Django 6.0, Django REST Framework, drf-spectacular, SQLite/PostgreSQL, pytest, ruff, black, mypy.

**Spec:** `docs/superpowers/specs/2026-12-09-session-security-design.md`

## Global Constraints

- Python >= 3.12, Django >= 6.0.3; SQLite (dev/test) and PostgreSQL (prod/CI) must both work.
- No new runtime dependency; user-agent labels use a hand-written heuristic.
- ruff + black at line length 100; `uv run mypy apps config` must pass.
- Every new function has a docstring; every new module has a module docstring.
- All new UI text goes through `{% ui %}` / `gettext_lazy`; add zh_Hans catalogue entries.
- State-changing routes are POST-only; auth audit events are never exposed through `/api/v1/operations/`.
- Keep the session cookie name `sessionid`; do not force a site-wide logout on deploy.
- Never store session keys, API token keys or bot secrets in logs/audit details.
- Tests use the shared factories in `tests/factories.py` where a user/page is needed.
- Commit after every task; every commit message ends with `Co-Authored-By: Claude Code <noreply@anthropic.com>`.

## Review Focus

- A session created before this deploy has no `_us_*` keys and must be adopted, not logged out, including sessions restored by `client.force_login`.
- Idle expiry must be enforced from session data even when the `UserSession.last_seen_at` projection is stale by one touch interval.
- Password change must keep the current device signed in and point its `UserSession` row at Django's rotated key, while other devices fail on their next request.
- Revoking the current device must log it out and remove both the Django session row and the projection; revoking others must not touch the caller.
- An expired or revoked API token must produce a 401 `AuthenticationFailed`, never a 500, and must not be accepted by `BlockedIpMiddleware`'s credential check.

---

### Task 1: Settings and lifecycle models

**Files:**
- Create: `apps/user/models/session.py`
- Create: `apps/user/models/auth_event.py`
- Create: `apps/user/models/api_token.py`
- Modify: `apps/user/models/__init__.py`
- Modify: `config/settings/base.py`
- Create: `apps/user/tests/test_session_models.py`
- Create: `apps/user/migrations/0009_sessions_tokens_and_auth_events.py` (generated)

**Interfaces:**
- Consumes: existing `WikiUser`.
- Produces: `UserSession` (fields `session_key`, `user`, `remember`, `user_agent`, `device`, `ip_address`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at`, `revoked_reason`; property `is_active`), `AuthEvent` (fields per spec §8.11, property `__str__`), `ApiToken` (`key`, `user`, `label`, `created_at`, `expires_at`, `last_used_at`, `revoked_at`, `revoked_reason`, `created_ip`; property `is_active`). Settings constants `DJANKI_SESSION_IDLE_HOURS` (12), `DJANKI_SESSION_ABSOLUTE_HOURS` (24), `DJANKI_REMEMBER_IDLE_DAYS` (30), `DJANKI_REMEMBER_ABSOLUTE_DAYS` (90), `DJANKI_SESSION_TOUCH_SECONDS` (300), `DJANKI_MAX_SESSIONS_PER_USER` (0), `DJANKI_API_TOKEN_DAYS` (180), `DJANKI_API_TOKEN_MAX_DAYS` (365), `DJANKI_LOGIN_FAILURE_LIMIT` (10), `DJANKI_LOGIN_FAILURE_WINDOW_MINUTES` (15), `DJANKI_PASSWORD_RESET_HOURLY_LIMIT` (5), `DJANKI_LOGIN_NOTIFY_NEW_DEVICE` (True), `DJANKI_REVOKE_SESSIONS_ON_BLOCK` (False).

- [ ] **Step 1: Write failing model tests**

```python
# apps/user/tests/test_session_models.py
pytestmark = pytest.mark.django_db

def test_user_session_is_active_only_before_expiry(user):
    row = UserSession.objects.create(session_key="k" * 40, user=user, device="Chrome on macOS",
        last_seen_at=timezone.now(), expires_at=timezone.now() + timedelta(hours=1))
    assert row.is_active
    row.expires_at = timezone.now() - timedelta(seconds=1)
    assert not row.is_active
    row.revoked_at = timezone.now()
    assert not row.is_active

def test_api_token_is_active_requires_expiry_and_revocation(plain_user):
    token = ApiToken.objects.create(key="a" * 64, user=plain_user, label="cli",
        expires_at=timezone.now() + timedelta(days=1))
    assert token.is_active
    token.expires_at = timezone.now() - timedelta(seconds=1)
    assert not token.is_active

def test_default_lifetimes_are_public_site_values(settings):
    assert settings.DJANKI_SESSION_IDLE_HOURS == 12
    assert settings.DJANKI_SESSION_ABSOLUTE_HOURS == 24
    assert settings.DJANKI_REMEMBER_IDLE_DAYS == 30
    assert settings.DJANKI_REMEMBER_ABSOLUTE_DAYS == 90
    assert settings.DJANKI_API_TOKEN_DAYS == 180
```

- [ ] **Step 2: Run tests to verify the models are missing**

Run: `uv run pytest apps/user/tests/test_session_models.py -q`
Expected: FAIL with `ImportError`/`NameError` for `UserSession`/`ApiToken`.

- [ ] **Step 3: Implement the three models**

Follow spec §8.2, §8.9 and §8.11 exactly. `UserSession.Meta` uses `ordering = ["-last_seen_at"]` and `indexes = [models.Index(fields=["user", "revoked_at", "-last_seen_at"], name="idx_us_user_active")]`. `AuthEvent.Meta` uses `indexes = [models.Index(fields=["event", "identifier_hash", "created_at"], name="idx_auth_event_throttle"), models.Index(fields=["user", "-created_at"], name="idx_auth_event_user_time")]`. Export the three models from `apps/user/models/__init__.py`.

- [ ] **Step 4: Add settings**

In `config/settings/base.py`, add `_env_int(name: str, default: int) -> int` and `_env_bool(name: str, default: bool) -> bool` helpers near the top, then the `DJANKI_*` constants from the Interfaces block. Add explicit `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"` and `SESSION_COOKIE_AGE = 90 * 86400`. Keep the cookie name default.

- [ ] **Step 5: Generate and inspect the migration**

Run: `uv run python manage.py makemigrations user`
Expected: `0009_...` creates `UserSession`, `ApiToken`, `AuthEvent`. Do not remove `rest_framework.authtoken` yet.

- [ ] **Step 6: Run the model tests and Django checks**

Run: `uv run pytest apps/user/tests/test_session_models.py -q && uv run python manage.py check`
Expected: PASS and no check errors.

- [ ] **Step 7: Commit**

```bash
git add apps/user/models apps/user/migrations/0009_* apps/user/tests/test_session_models.py config/settings/base.py
git commit -m "feat(user): add session, auth event and API token models"
```

---

### Task 2: Private audit and throttle services

**Files:**
- Create: `apps/user/services/audit.py`
- Create: `apps/user/tests/test_audit.py`

**Interfaces:**
- Consumes: `AuthEvent`, settings limits.
- Produces:
  - Event constants `EVENT_LOGIN = "auth.login"`, `EVENT_LOGIN_FAILED`, `EVENT_LOGIN_THROTTLED`, `EVENT_LOGOUT`, `EVENT_SESSION_EXPIRED`, `EVENT_SESSION_REVOKED`, `EVENT_SESSIONS_REVOKED`, `EVENT_PASSWORD_CHANGED`, `EVENT_PASSWORD_RESET_REQUESTED`, `EVENT_PASSWORD_RESET_THROTTLED`, `EVENT_TOKEN_CREATED`, `EVENT_TOKEN_REVOKED`, `EVENT_TOKEN_ROTATED`, `EVENT_BOT_CREDENTIAL_CREATED`, `EVENT_BOT_CREDENTIAL_REVOKED`, `EVENT_NEW_DEVICE_NOTIFIED`, `EVENT_ACCOUNT_DELETED`.
  - `record_auth_event(*, event: str, user=None, username: str = "", identifier: str = "", ip_address: str | None = None, user_agent: str = "", device: str = "", details: dict | None = None) -> AuthEvent`
  - `auth_event_count(*, event: str, identifier: str, since: datetime) -> int`
  - `is_login_throttled(identifier: str, *, now=None) -> bool`
  - `is_password_reset_throttled(identifier: str, *, now=None) -> bool`

- [ ] **Step 1: Write failing tests**

```python
def test_record_auth_event_hashes_identifier_and_keeps_metadata(user):
    event = record_auth_event(event=EVENT_LOGIN, user=user, identifier="Alice",
        ip_address="192.0.2.10", user_agent="UA", device="Chrome on macOS",
        details={"remember": True})
    assert len(event.identifier_hash) == 64
    assert event.identifier_hash == event.identifier_hash.lower()
    assert event.username == "Alice"
    assert event.details == {"remember": True}

def test_login_throttle_counts_only_the_window(plain_user):
    for _ in range(settings.DJANKI_LOGIN_FAILURE_LIMIT):
        record_auth_event(event=EVENT_LOGIN_FAILED, identifier="bob", ip_address="192.0.2.1")
    assert is_login_throttled("bob")
    assert not is_login_throttled("alice")

def test_password_reset_throttle_uses_accepted_requests():
    for _ in range(settings.DJANKI_PASSWORD_RESET_HOURLY_LIMIT):
        record_auth_event(event=EVENT_PASSWORD_RESET_REQUESTED, identifier="a@example.com")
    assert is_password_reset_throttled("a@example.com")

def test_auth_events_never_enter_the_public_operation_log():
    record_auth_event(event=EVENT_LOGIN_FAILED, identifier="bob", ip_address="192.0.2.1")
    assert not OperationLog.objects.filter(event__startswith="auth.").exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/user/tests/test_audit.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement `audit.py`**

`identifier_hash` is `hashlib.sha256(identifier.casefold().encode()).hexdigest()`; empty identifiers store `""`. `auth_event_count` filters `event`, `identifier_hash`, `created_at__gte`. `is_login_throttled` counts `EVENT_LOGIN_FAILED` since `now - DJANKI_LOGIN_FAILURE_WINDOW_MINUTES`; `is_password_reset_throttled` counts `EVENT_PASSWORD_RESET_REQUESTED` since `now - 1 hour`. Never raise from `record_auth_event`; the caller decides whether a write failure matters.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/user/tests/test_audit.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/user/services/audit.py apps/user/tests/test_audit.py
git commit -m "feat(user): add private auth audit and throttling services"
```

---

### Task 3: Device labels and session lifecycle services

**Files:**
- Create: `apps/user/network.py`
- Modify: `apps/user/middleware.py` (re-export `client_ip`, keep behaviour)
- Create: `apps/user/services/sessions.py`
- Create: `apps/user/management/commands/prune_user_sessions.py`
- Create: `apps/user/tests/test_sessions.py`

**Interfaces:**
- Consumes: `UserSession`, `AuthEvent`, `audit` constants/functions, settings.
- Produces:
  - `client_ip` and `_is_trusted_proxy` moved to `apps/user/network.py`; `apps.user.middleware.client_ip` remains importable.
  - `describe_device(user_agent: str) -> str`
  - `session_lifetimes(remember: bool) -> tuple[timedelta, timedelta]`
  - `begin_session(request: HttpRequest, *, remember: bool, notifications_url: str = "") -> UserSession`
  - `enforce_session_lifecycle(request: HttpRequest) -> str | None`
  - `adopt_session(request: HttpRequest) -> UserSession`
  - `rekey_session(*, old_key: str, new_key: str) -> int`
  - `on_password_changed(request: HttpRequest, user: WikiUser) -> None`
  - `end_session(request: HttpRequest, *, reason: str = "logout") -> None`
  - `revoke_session(row: UserSession, *, actor, reason: str, request: HttpRequest | None = None) -> None`
  - `revoke_all_sessions(user: WikiUser, *, except_key: str | None = None, actor, reason: str) -> int`
  - `list_active_sessions(user: WikiUser) -> QuerySet[UserSession]`
  - `enforce_device_limit(user: WikiUser, *, current_key: str) -> int`
  - `prune_sessions(cutoff: datetime) -> int`

- [ ] **Step 1: Write failing tests**

Use a helper that builds a request with a real session store:

```python
def _request_for(user):
    request = RequestFactory().get("/")
    request.session = SessionStore()
    request.session.create()
    request.user = user
    return request

def test_describe_device_labels_common_clients():
    assert describe_device(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ) == "Chrome on macOS"
    assert describe_device(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"
    ) == "Firefox on Windows"
    assert describe_device(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
    ) == "Safari on iOS"
    assert describe_device("curl/8.7") == "Unknown device"

def test_begin_session_writes_tier_and_row(plain_user):
    request = _request_for(plain_user)
    row = begin_session(request, remember=True)
    assert request.session["_us_remember"] is True
    assert row.session_key == request.session.session_key
    assert row.expires_at > timezone.now() + timedelta(days=89)

def test_idle_expiry_logs_out(plain_user):
    request = _request_for(plain_user)
    begin_session(request, remember=False)
    request.session["_us_last_seen"] = (timezone.now() - timedelta(hours=13)).isoformat()
    assert enforce_session_lifecycle(request) == "idle_timeout"
    assert not request.user.is_authenticated

def test_absolute_expiry_logs_out_even_with_recent_activity(plain_user):
    request = _request_for(plain_user)
    begin_session(request, remember=True)
    request.session["_us_created"] = (timezone.now() - timedelta(days=91)).isoformat()
    assert enforce_session_lifecycle(request) == "expired"
    assert not request.user.is_authenticated

def test_revoke_session_deletes_django_session(plain_user):
    request = _request_for(plain_user)
    row = begin_session(request, remember=False)
    revoke_session(row, actor=plain_user, reason="user_requested")
    assert not Session.objects.filter(session_key=row.session_key).exists()
    row.refresh_from_db(); assert row.revoked_at is not None

def test_password_change_keeps_current_device_and_rekeys(plain_user):
    request = _request_for(plain_user)
    login(request, plain_user)
    row = begin_session(request, remember=False)
    old_key = request.session.session_key
    on_password_changed(request, plain_user)
    row.refresh_from_db()
    assert row.session_key == request.session.session_key != old_key
    assert row.revoked_at is None

def test_touch_writes_at_most_once_per_interval(plain_user):
    request = _request_for(plain_user)
    row = begin_session(request, remember=False)
    row.last_seen_at = timezone.now() - timedelta(hours=1)
    row.save(update_fields=["last_seen_at"])
    request.session["_us_last_seen"] = (timezone.now() - timedelta(minutes=1)).isoformat()
    assert enforce_session_lifecycle(request) is None
    row.refresh_from_db()
    assert row.last_seen_at < timezone.now() - timedelta(minutes=30)

def test_device_limit_evicts_least_recent_and_keeps_current(plain_user, settings):
    settings.DJANKI_MAX_SESSIONS_PER_USER = 2
    first = _request_for(plain_user)
    first_row = begin_session(first, remember=False)
    first_row.last_seen_at = timezone.now() - timedelta(hours=2)
    first_row.save(update_fields=["last_seen_at"])
    second = _request_for(plain_user)
    begin_session(second, remember=False)
    third = _request_for(plain_user)
    current = begin_session(third, remember=False)
    assert UserSession.objects.filter(user=plain_user, revoked_at__isnull=True).count() == 2
    first_row.refresh_from_db()
    assert first_row.revoked_at is not None
    assert UserSession.objects.get(pk=current.pk).revoked_at is None

def test_prune_removes_old_rows(plain_user):
    old = UserSession.objects.create(session_key="o" * 40, user=plain_user, device="x",
        last_seen_at=timezone.now() - timedelta(days=60),
        expires_at=timezone.now() - timedelta(days=40))
    prune_sessions(timezone.now() - timedelta(days=30))
    assert not UserSession.objects.filter(pk=old.pk).exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/user/tests/test_sessions.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement `network.py` and `sessions.py`**

Move the IP helpers without changing their behaviour. Implement session storage keys as ISO strings (`timezone.now().isoformat()`), parsed with `datetime.fromisoformat`. `begin_session` follows spec §8.5 step order, computes `is_new_device` before inserting the row, calls `enforce_device_limit`, and passes `notifications_url` to the new-device notifier when present. `enforce_session_lifecycle` returns `None` after adoption/touch and `"idle_timeout"` or `"expired"` after logging out, recording `EVENT_SESSION_EXPIRED` with the reason; it sets `request.user = AnonymousUser()` after `logout(request)`. `end_session` marks the request's row revoked, records `EVENT_LOGOUT`, and never calls `logout()` itself. Revocation deletes rows from `django.contrib.sessions.models.Session` by key. If `rekey_session` matches no row (a legacy session), the middleware's adoption path covers it on the next request. `list_active_sessions` filters `revoked_at__isnull=True, expires_at__gt=now`. The management command deletes rows whose `expires_at`/`revoked_at` is older than 30 days by default.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/user/tests/test_sessions.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/user/network.py apps/user/middleware.py apps/user/services/sessions.py apps/user/management/commands/prune_user_sessions.py apps/user/tests/test_sessions.py
git commit -m "feat(user): add session lifetime and revocation services"
```

---

### Task 4: Session middleware, login tiers and legacy adoption

**Files:**
- Modify: `apps/user/middleware.py` (add `SessionSecurityMiddleware`)
- Modify: `config/settings/base.py` (middleware order)
- Modify: `apps/webui/forms.py` (`LoginForm.remember`)
- Modify: `apps/webui/views/accounts.py` (`login_view`, `register_view`)
- Modify: `apps/webui/templates/webui/login.html`
- Create: `apps/webui/test_session_login.py`

**Interfaces:**
- Consumes: `begin_session`, `enforce_session_lifecycle`, `session_lifetimes`.
- Produces: `SessionSecurityMiddleware` in the chain after `DeletedUserMiddleware`; `LoginForm.remember: BooleanField(required=False)`; login/register views start tracked sessions.

- [ ] **Step 1: Write failing tests**

```python
def test_login_defaults_to_browser_session(client, plain_user):
    response = client.post("/login/", {"username": plain_user.username,
        "password": "factory-password"})
    assert response.status_code == 302
    assert client.session["_us_remember"] is False
    assert client.session.get_expire_at_browser_close() is True

def test_remember_login_sets_ninety_day_expiry(client, plain_user):
    client.post("/login/", {"username": plain_user.username,
        "password": "factory-password", "remember": "on"})
    assert client.session["_us_remember"] is True
    assert client.session.get_expire_at_browser_close() is False

def test_session_key_rotates_on_login(client, plain_user):
    client.get("/login/")
    before = client.session.session_key
    client.post("/login/", {"username": plain_user.username, "password": "factory-password"})
    assert client.session.session_key != before

def test_legacy_session_is_adopted_not_logged_out(client, plain_user):
    client.force_login(plain_user)
    session = client.session
    for key in ("_us_created", "_us_last_seen", "_us_remember"):
        session.pop(key, None)
    session.save()
    response = client.get("/preferences/")
    assert response.status_code == 200
    assert UserSession.objects.filter(user=plain_user).exists()

def test_logout_revokes_the_current_session(client, plain_user):
    client.force_login(plain_user)
    client.get("/preferences/")
    row = UserSession.objects.get(user=plain_user, revoked_at__isnull=True)
    client.post("/logout/")
    row.refresh_from_db()
    assert row.revoked_at is not None
    assert AuthEvent.objects.filter(event=EVENT_LOGOUT, user=plain_user).exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/webui/test_session_login.py -q`
Expected: FAIL on the new session keys/labels.

- [ ] **Step 3: Implement the middleware and views**

`SessionSecurityMiddleware` calls `enforce_session_lifecycle` for authenticated requests only and returns `get_response(request)` in all cases. Insert it in `MIDDLEWARE` between `DeletedUserMiddleware` and `UserTimezoneMiddleware`. Add the `remember` checkbox to `LoginForm` with label "Keep me signed in on this device"; pass `cleaned_data.get("remember", False)` to `begin_session` after `login()` together with `notifications_url=request.build_absolute_uri(reverse("wiki-preferences")) + "?section=sessions"`. Registration starts a non-remembered session with the same URL. In `logout_view`, call `end_session(request, reason="logout")` before `logout(request)`. Add the checkbox and helper text to `login.html` inside the form.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/webui/test_session_login.py -q && uv run pytest apps/webui/tests.py -q`
Expected: PASS. If a legacy test asserts a page while forcing login, it now also creates a `UserSession` row; adjust only assertions, not behaviour.

- [ ] **Step 5: Commit**

```bash
git add apps/user/middleware.py config/settings/base.py apps/webui/forms.py apps/webui/views/accounts.py apps/webui/templates/webui/login.html apps/webui/test_session_login.py
git commit -m "feat(webui): add remember-me tiers and session middleware"
```

---

### Task 5: API token model migration and authentication

**Files:**
- Modify: `apps/user/authentication.py` (`ApiTokenAuthentication`)
- Modify: `config/settings/base.py` (drop `rest_framework.authtoken`, swap auth class)
- Modify: `apps/user/middleware.py` (`_has_credentials`)
- Modify: `apps/user/tests/test_authentication.py`, `apps/user/tests/test_ip_blocks.py`
- Create: `apps/user/migrations/0010_tokens_from_authtoken.py`
- Create: `apps/user/tests/test_token_auth.py`

**Interfaces:**
- Consumes: `ApiToken`, `auth_event_count`/`record_auth_event`.
- Produces: `ApiTokenAuthentication(TokenAuthentication)` with `keyword = "Token"`, `model = ApiToken`; settings use it in `DEFAULT_AUTHENTICATION_CLASSES`. Migration callable `copy_legacy_tokens(apps, schema_editor)`.

- [ ] **Step 1: Write failing tests**

```python
def test_expired_token_is_rejected(plain_user):
    token = ApiToken.objects.create(key="b" * 64, user=plain_user, label="cli",
        expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(AuthenticationFailed):
        ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {token.key}"))

def test_revoked_and_deleted_user_tokens_are_rejected(plain_user):
    revoked = ApiToken.objects.create(key="c" * 64, user=plain_user, label="cli",
        expires_at=timezone.now() + timedelta(days=1), revoked_at=timezone.now())
    with pytest.raises(AuthenticationFailed):
        ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {revoked.key}"))
    plain_user.is_deleted = True; plain_user.save(update_fields=["is_deleted"])
    live = ApiToken.objects.create(key="f" * 64, user=plain_user, label="cli",
        expires_at=timezone.now() + timedelta(days=1))
    with pytest.raises(AuthenticationFailed):
        ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {live.key}"))

def test_valid_token_updates_last_used_at_most_once_per_minute(plain_user):
    token = ApiToken.objects.create(key="d" * 64, user=plain_user, label="cli",
        expires_at=timezone.now() + timedelta(days=1))
    ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {token.key}"))
    token.refresh_from_db()
    first = token.last_used_at
    assert first is not None
    ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {token.key}"))
    token.refresh_from_db(); assert token.last_used_at == first

def test_migration_copies_legacy_rows(transactional_db, plain_user):
    with connection.cursor() as cursor:
        cursor.execute("CREATE TABLE IF NOT EXISTS authtoken_token "
                       "(key varchar(40) PRIMARY KEY, user_id bigint NOT NULL)")
        cursor.execute(
            "INSERT INTO authtoken_token (key, user_id) VALUES (%s, %s)",
            ["e" * 40, plain_user.pk],
        )
    module = importlib.import_module("apps.user.migrations.0010_tokens_from_authtoken")
    module.copy_legacy_tokens(django_apps, SimpleNamespace(connection=connection))
    assert ApiToken.objects.filter(key="e" * 40, user=plain_user).exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/user/tests/test_token_auth.py -q`
Expected: FAIL (class/migration missing).

- [ ] **Step 3: Implement authentication, settings and migration**

Override `authenticate_credentials(key)` in `ApiTokenAuthentication`: load `ApiToken.objects.select_related("user").get(key=key)`, raise `AuthenticationFailed("Invalid token.")` when missing, reject `revoked_at`, `expires_at <= now`, inactive/deleted user, otherwise update `last_used_at` when it is null or older than 60 seconds and call `record_last_used_ip`. Remove `rest_framework.authtoken` from `INSTALLED_APPS` and swap the auth class. `_has_credentials` queries `ApiToken` with `expires_at__gt=now`, `revoked_at__isnull=True`, active/non-deleted user. Rewrite existing tests that import `Token` to create `ApiToken`.

The data migration uses `connection.introspection.table_names()`, skips when `authtoken_token` is absent, selects `key, user_id` with raw SQL, and inserts `ApiToken` rows with `expires_at = timezone.now() + timedelta(days=180)`, `label="Migrated token"`, `created_ip=None`.

- [ ] **Step 4: Run the auth and IP-block tests**

Run: `uv run pytest apps/user/tests/test_token_auth.py apps/user/tests/test_authentication.py apps/user/tests/test_ip_blocks.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/user/authentication.py apps/user/middleware.py config/settings/base.py apps/user/migrations/0010_* apps/user/tests
git commit -m "feat(user): authenticate API tokens with expiry and revocation"
```

---

### Task 6: API token services and REST endpoints

**Files:**
- Create: `apps/user/services/tokens.py`
- Create: `apps/api/views/tokens.py`
- Modify: `apps/api/views/__init__.py`
- Modify: `apps/api/urls.py`
- Create: `apps/api/tests/test_tokens.py`
- Create: `apps/user/tests/test_tokens.py`

**Interfaces:**
- Consumes: `ApiToken`, `record_auth_event`, `require`.
- Produces:
  - `create_api_token(*, user: WikiUser, label: str, days: int | None, actor) -> tuple[ApiToken, str]`
  - `revoke_api_token(token: ApiToken, *, actor, reason: str = "") -> ApiToken`
  - `rotate_api_token(token: ApiToken, *, days: int | None, actor) -> tuple[ApiToken, str]`
  - `revoke_all_api_tokens(user: WikiUser, *, reason: str = "") -> int`
  - `TokenListCreateView`, `TokenRevokeView`, `TokenRotateView`; routes `api-token-list`, `api-token-revoke`, `api-token-rotate`.

- [ ] **Step 1: Write failing service tests**

```python
def test_create_and_revoke_token(plain_user):
    token, key = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    assert len(key) == 64
    assert token.is_active
    revoke_api_token(token, actor=plain_user)
    token.refresh_from_db(); assert not token.is_active
    assert AuthEvent.objects.filter(event=EVENT_TOKEN_REVOKED, user=plain_user).exists()

def test_token_expiry_is_capped(plain_user):
    with pytest.raises(ContentValidationError):
        create_api_token(user=plain_user, label="cli", days=999, actor=plain_user)

def test_rotate_revokes_old_and_returns_new(plain_user):
    token, _ = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    new, key = rotate_api_token(token, days=30, actor=plain_user)
    token.refresh_from_db()
    assert token.revoked_at is not None and new.key == key
```

- [ ] **Step 2: Write failing API tests**

```python
def test_list_hides_keys_and_create_returns_once(plain_user):
    api = APIClient()
    api.force_login(plain_user)
    created = api.post("/api/v1/tokens/", {"label": "cli", "days": 30}, format="json")
    assert created.status_code == 201
    assert "key" in created.json()
    listing = api.get("/api/v1/tokens/")
    assert listing.status_code == 200
    assert all("key" not in item for item in listing.json()["results"])

def test_cannot_revoke_another_users_token(user, plain_user):
    api = APIClient()
    api.force_login(user)
    token, _ = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    response = api.delete(f"/api/v1/tokens/{token.pk}/")
    assert response.status_code == 404
```

- [ ] **Step 3: Run to verify failure**

Run: `uv run pytest apps/user/tests/test_tokens.py apps/api/tests/test_tokens.py -q`
Expected: FAIL (modules/views missing).

- [ ] **Step 4: Implement services and endpoints**

Creating/revoking a token for oneself needs no extra permission; when `actor.pk != user.pk`, `require(actor, "change_user_rights")`. Validate `1 <= days <= DJANKI_API_TOKEN_MAX_DAYS`; default `DJANKI_API_TOKEN_DAYS`; set `created_ip=actor.last_used_ip`. Every service records its audit event. Views filter `user=request.user`, return 404 for others, and use the existing error envelope. The list serializer exposes `id`, `label`, `created_at`, `expires_at`, `last_used_at`, `revoked_at`, `is_active`; rotation response includes the new plaintext key once. Add routes under `/api/v1/tokens/` and update `apps/api/views/__init__.py`.

- [ ] **Step 5: Run the tests**

Run: `uv run pytest apps/user/tests/test_tokens.py apps/api/tests/test_tokens.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apps/user/services/tokens.py apps/api/views/tokens.py apps/api/views/__init__.py apps/api/urls.py apps/api/tests/test_tokens.py apps/user/tests/test_tokens.py
git commit -m "feat(api): add expiring, rotatable API token endpoints"
```

---

### Task 7: Password change and password reset linkage

**Files:**
- Modify: `apps/webui/views/users.py` (password-change section, `password_reset_confirm_view`)
- Create: `apps/webui/test_password_sessions.py`

**Interfaces:**
- Consumes: `on_password_changed`, `revoke_all_sessions`, `revoke_all_api_tokens`.
- Produces: password change keeps the current device with a re-keyed row and revokes others; reset revokes every session and API token.

- [ ] **Step 1: Write failing tests**

```python
def test_password_change_keeps_current_and_revokes_other_sessions(client, user):
    other = Client(); other.force_login(user)
    other.get("/preferences/")
    client.force_login(user)
    client.get("/preferences/")
    current_key = client.session.session_key
    response = client.post("/preferences/", {"section": "password",
        "current_password": "factory-password", "new_password": "new-password-123",
        "confirm_password": "new-password-123"})
    assert response.status_code == 302
    assert client.session.session_key != current_key
    assert UserSession.objects.filter(user=user, revoked_at__isnull=False).exists()
    other.get("/preferences/")
    assert other.session.get("_auth_user_id") is None

def test_password_reset_revokes_all_sessions_and_tokens(client, user):
    token, _ = create_api_token(user=user, label="cli", days=30, actor=user)
    client.force_login(user)
    client.get("/preferences/")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    reset = default_token_generator.make_token(user)
    client.post(f"/password-reset/{uid}/{reset}/", {"new_password": "new-password-123",
        "confirm_password": "new-password-123"})
    token.refresh_from_db()
    assert token.revoked_at is not None
    assert not UserSession.objects.filter(user=user, revoked_at__isnull=True).exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/webui/test_password_sessions.py -q`
Expected: FAIL (other session still authenticated; token still active).

- [ ] **Step 3: Wire the services**

Replace the direct `update_session_auth_hash` call with `on_password_changed(request, user)` after `set_password`/save. In `password_reset_confirm_view`, after saving the password call `revoke_all_sessions(user, reason="password_reset")` and `revoke_all_api_tokens(user, reason="password_reset")`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/webui/test_password_sessions.py apps/webui/test_user_pages.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/webui/views/users.py apps/webui/test_password_sessions.py
git commit -m "feat(user): revoke other sessions and tokens on credential changes"
```

---

### Task 8: Sessions preferences page

**Files:**
- Modify: `apps/webui/views/users.py` (`PREFERENCES_SECTIONS`, context, POST handler)
- Modify: `apps/webui/templates/webui/preferences.html` (nav + include)
- Create: `apps/webui/templates/webui/_preferences_sessions.html`
- Create: `apps/webui/test_sessions_ui.py`

**Interfaces:**
- Consumes: `list_active_sessions`, `revoke_session`, `revoke_all_sessions`, `revoke_all_api_tokens`, `AuthEvent`.
- Produces: `/preferences/?section=sessions` with device table, revoke actions and last 20 events; POST-only actions `revoke` (`session_id`) and `revoke_others` (`also_tokens`). Context rows are dicts `{id, device, ip_address, created_at, last_seen_at, is_current}` — never model instances, so `session_key` cannot leak into the template.

- [ ] **Step 1: Write failing view tests**

```python
def test_sessions_page_lists_only_my_devices(client, user, plain_user):
    client.force_login(user)
    client.get("/preferences/")
    other = Client(); other.force_login(plain_user); other.get("/preferences/")
    response = client.get("/preferences/?section=sessions")
    content = response.content.decode()
    assert plain_user.username not in content
    assert response.context["active_sessions"]

def test_revoke_other_session_keeps_current(client, user):
    other = Client(); other.force_login(user); other.get("/preferences/")
    client.force_login(user); client.get("/preferences/")
    row = UserSession.objects.exclude(session_key=client.session.session_key).get(user=user)
    client.post("/preferences/", {"section": "sessions", "action": "revoke",
        "session_id": row.pk})
    assert UserSession.objects.get(pk=row.pk).revoked_at is not None
    client.get("/preferences/")
    assert client.session.get("_auth_user_id") == str(user.pk)

def test_revoke_others_removes_all_but_current(client, user):
    other = Client(); other.force_login(user); other.get("/preferences/")
    client.force_login(user); client.get("/preferences/")
    current = client.session.session_key
    client.post("/preferences/", {"section": "sessions", "action": "revoke_others"})
    rows = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    assert rows.count() == 1
    assert rows.get().session_key == current
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/webui/test_sessions_ui.py -q`
Expected: FAIL (section falls back to profile; no context).

- [ ] **Step 3: Implement the section**

Add `"sessions"` to `PREFERENCES_SECTIONS` and a nav link using the `monitor` icon. In `preferences_view`, build `active_sessions` as the dict shape from the Interfaces block (compute `is_current` by comparing `row.session_key` with `request.session.session_key` in the view) and `recent_auth_events` (last 20 for the user). Handle POST actions before the generic form dispatch: fetch rows with `user=request.user` (404 otherwise), call `revoke_session`/`revoke_all_sessions`, optionally `revoke_all_api_tokens` and bot credentials when `also_tokens` is present, then redirect to `?section=sessions`. The include renders the table, the "This device" chip, revoke buttons, the sign-out-everywhere form and the activity list. Toast the result with `messages.success`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/webui/test_sessions_ui.py apps/webui/test_session_login.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/webui/views/users.py apps/webui/templates/webui/preferences.html apps/webui/templates/webui/_preferences_sessions.html apps/webui/test_sessions_ui.py
git commit -m "feat(webui): add active sessions management to preferences"
```

---

### Task 9: Tokens preferences page and bot self-service

**Files:**
- Modify: `apps/user/services/credentials.py` (self-service)
- Modify: `apps/webui/forms.py` (`ApiTokenCreateForm`, `BotCredentialCreateForm`)
- Modify: `apps/webui/views/users.py` (tokens section context + POST handling)
- Modify: `apps/webui/templates/webui/preferences.html` (nav + include)
- Create: `apps/webui/templates/webui/_preferences_tokens.html`
- Create: `apps/webui/test_tokens_ui.py`
- Modify: `apps/user/tests/test_authentication.py` (self-service assertion)

**Interfaces:**
- Consumes: `create_api_token`, `revoke_api_token`, `rotate_api_token`, `create_bot_credential`, `revoke_bot_credential`.
- Produces: `/preferences/?section=tokens`; POST actions `create_token`, `revoke_token`, `rotate_token`, `create_bot`, `revoke_bot`; forms with `label`/`name` and `days` choices. Context lists are dicts `{id, label, created_at, expires_at, last_used_at, is_active}` (API tokens) and `{credential_id, name, created_at, expires_at, last_used_at, is_active}` (bot credentials) — never model instances, so `key`/`password_hash` cannot leak into the template.

- [ ] **Step 1: Write failing tests**

```python
def test_create_token_shows_secret_once(client, user):
    client.force_login(user)
    response = client.post("/preferences/", {"section": "tokens", "action": "create_token",
        "label": "cli", "days": "30"})
    assert response.status_code == 200
    assert response.context["issued_token"]
    listing = client.get("/preferences/?section=tokens")
    assert listing.context["issued_token"] is None
    assert all("key" not in row for row in listing.context["api_tokens"])

def test_bot_self_service_requires_bot_permission(client, plain_user):
    client.force_login(plain_user)
    response = client.post("/preferences/", {"section": "tokens", "action": "create_bot",
        "name": "nightly", "days": "30"})
    assert response.status_code == 200
    assert BotCredential.objects.filter(user=plain_user).count() == 0

def test_bot_self_service_allows_bot_user(client, user):
    user.user_permissions.add(Permission.objects.get(codename="bot"))
    client.force_login(user)
    response = client.post("/preferences/", {"section": "tokens", "action": "create_bot",
        "name": "nightly", "days": "30"})
    assert response.status_code == 200
    assert response.context["issued_bot_secret"]
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/webui/test_tokens_ui.py -q`
Expected: FAIL (section missing/forms missing).

- [ ] **Step 3: Implement self-service and the section**

Change `create_bot_credential`/`revoke_bot_credential` so `actor.pk == user.pk`/`credential.user_id == actor.pk` skips `require(actor, "change_user_rights")` (still requiring `user.bot` for creation). Add both forms with `days` choices `[("30", ...), ("90", ...), ("180", ...), ("365", ...)]` filtered by `DJANKI_API_TOKEN_MAX_DAYS`. Add `"tokens"` to `PREFERENCES_SECTIONS`, a nav link with the `shield` icon, and the include. Build the context lists as the dict shapes in the Interfaces block. Create actions return the page with `issued_token`/`issued_bot_secret` in context (render on POST, no redirect) so the secret is visible exactly once; list/rotate/revoke hide it. Cross-user ids return 404. Revoke and rotate record audit events through the services.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/webui/test_tokens_ui.py apps/user/tests/test_authentication.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/user/services/credentials.py apps/webui/forms.py apps/webui/views/users.py apps/webui/templates/webui/preferences.html apps/webui/templates/webui/_preferences_tokens.html apps/webui/test_tokens_ui.py apps/user/tests/test_authentication.py
git commit -m "feat(webui): add API token and bot password self-service"
```

---

### Task 10: Sign-in and password-reset throttling

**Files:**
- Modify: `apps/webui/views/accounts.py`
- Modify: `apps/webui/views/users.py`
- Create: `apps/webui/test_auth_throttle.py`

**Interfaces:**
- Consumes: `is_login_throttled`, `is_password_reset_throttled`, `record_auth_event`, constants.
- Produces: login failures recorded; at the limit a generic form error; reset requests always recorded (including unknown identifiers); above the limit no mail is sent and the same page renders.

- [ ] **Step 1: Write failing tests**

```python
def test_login_is_throttled_after_limit(client, plain_user, settings):
    settings.DJANKI_LOGIN_FAILURE_LIMIT = 2
    for _ in range(2):
        client.post("/login/", {"username": plain_user.username, "password": "wrong"})
    response = client.post("/login/", {"username": plain_user.username,
        "password": "factory-password"})
    assert response.status_code == 200
    assert b"Too many" in response.content
    assert AuthEvent.objects.filter(event=EVENT_LOGIN_THROTTLED).exists()

def test_unknown_reset_identifier_is_recorded_and_indistinguishable(client, mailoutbox):
    response = client.post("/password-reset/", {"identifier": "ghost@example.com"})
    known = client.post("/password-reset/", {"identifier": "no-such-user-either"})
    assert response.status_code == known.status_code == 200
    assert response.content == known.content
    assert not mailoutbox
    assert AuthEvent.objects.filter(event=EVENT_PASSWORD_RESET_REQUESTED).count() == 2

def test_reset_limit_skips_sending(client, user, settings, mailoutbox):
    user.email = "user@example.com"; user.save(update_fields=["email"])
    settings.DJANKI_PASSWORD_RESET_HOURLY_LIMIT = 1
    client.post("/password-reset/", {"identifier": user.email})
    client.post("/password-reset/", {"identifier": user.email})
    assert len(mailoutbox) == 1
    assert AuthEvent.objects.filter(event=EVENT_PASSWORD_RESET_THROTTLED).exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/webui/test_auth_throttle.py -q`
Expected: FAIL (no throttle events/behaviour).

- [ ] **Step 3: Integrate throttling**

In `login_view`, when the form is valid, check `is_login_throttled(username)`; if so add the generic non-field error and record `EVENT_LOGIN_THROTTLED`. Otherwise call `authenticate`; on `None` record `EVENT_LOGIN_FAILED` with the normalized username, IP and UA, then show the existing generic message. In `password_reset_request_view`, compute `identifier`, check the throttle, always record `EVENT_PASSWORD_RESET_REQUESTED` with the resolved user (or `None`) before sending, and when throttled record `EVENT_PASSWORD_RESET_THROTTLED` and skip sending while still rendering `webui/password_reset_done.html`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/webui/test_auth_throttle.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/webui/views/accounts.py apps/webui/views/users.py apps/webui/test_auth_throttle.py
git commit -m "feat(user): throttle sign-in failures and reset requests"
```

---

### Task 11: New-device sign-in email

**Files:**
- Modify: `apps/user/services/email.py` (`send_new_device_email`)
- Modify: `apps/user/services/sessions.py` (notification hook)
- Create: `apps/user/tests/test_new_device_email.py`

**Interfaces:**
- Consumes: `email_available`, `UserPreferences`, `EVENT_LOGIN`, `EVENT_NEW_DEVICE_NOTIFIED`.
- Produces: `send_new_device_email(*, user: WikiUser, device: str, ip_address: str | None, sessions_url: str) -> None`; `begin_session` notifies only for a previously unseen `(device, ip_address)` pair, at most once per hour.

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.django_db
def test_new_device_sends_one_email(client, user):
    user.email = "user@example.com"; user.email_confirmed_at = timezone.now(); user.save()
    UserPreferences.objects.update_or_create(user=user, defaults={"email_allow": True})
    client.post("/login/", {"username": user.username, "password": "factory-password"})
    assert len(mailoutbox) == 1
    assert "new sign-in" in mailoutbox[0].subject.lower()

def test_known_device_does_not_notify(user, mailoutbox):
    user.email = "user@example.com"; user.email_confirmed_at = timezone.now(); user.save()
    UserPreferences.objects.update_or_create(user=user, defaults={"email_allow": True})
    first = Client()
    first.post("/login/", {"username": user.username, "password": "factory-password"})
    second = Client()
    second.post("/login/", {"username": user.username, "password": "factory-password"})
    assert len(mailoutbox) == 1

def test_email_failure_does_not_block_login(client, user, monkeypatch):
    user.email = "user@example.com"; user.email_confirmed_at = timezone.now(); user.save()
    UserPreferences.objects.update_or_create(user=user, defaults={"email_allow": True})
    monkeypatch.setattr("apps.user.services.email.send_mail", lambda **kwargs: 1/0)
    response = client.post("/login/", {"username": user.username, "password": "factory-password"})
    assert response.status_code == 302
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/user/tests/test_new_device_email.py -q`
Expected: FAIL (no email).

- [ ] **Step 3: Implement the notification**

`send_new_device_email` follows the existing email-service style: check `email_available()`, a confirmed address, and `email_allow`, then `send_mail` with subject "New sign-in to your wiki account" and a body naming the device, IP, time and the absolute sessions URL. In `begin_session`, after recording `EVENT_LOGIN`, call a private `_maybe_notify_new_device(...)` only when `settings.DJANKI_LOGIN_NOTIFY_NEW_DEVICE`, `is_new_device`, and no `EVENT_NEW_DEVICE_NOTIFIED` exists for the user in the last hour; wrap the send in `try/except Exception` with `logging.exception`, and record `EVENT_NEW_DEVICE_NOTIFIED` on success. The sessions URL is built by the caller (views pass `request.build_absolute_uri(reverse("wiki-preferences")) + "?section=sessions"`) or by a small helper in the web layer; keep the email service free of URL reversing.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/user/tests/test_new_device_email.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/user/services/email.py apps/user/services/sessions.py apps/user/tests/test_new_device_email.py
git commit -m "feat(user): notify users about sign-ins from new devices"
```

---

### Task 12: Soft deletion and block-time revocation

**Files:**
- Modify: `apps/user/services/accounts.py` (`soft_delete_user`)
- Modify: `apps/user/services/blocks.py` (`revoke_sessions`)
- Modify: `apps/user/admin.py` (delete action, read-only registrations)
- Create: `apps/user/tests/test_soft_delete.py`
- Modify: `apps/user/tests/test_blocks.py`

**Interfaces:**
- Consumes: `revoke_all_sessions`, `revoke_all_api_tokens`, bot-credential revocation, `record_auth_event`, `require`.
- Produces:
  - `soft_delete_user(*, user: WikiUser, actor, reason: str = "") -> WikiUser`
  - `block_user(..., revoke_sessions: bool | None = None)`; when `None`, use `settings.DJANKI_REVOKE_SESSIONS_ON_BLOCK`.
  - Admin action `soft_delete_selected`.

- [ ] **Step 1: Write failing tests**

```python
def test_soft_delete_revokes_everything(user, plain_user):
    plain_user.user_permissions.add(Permission.objects.get(codename="bot"))
    client = Client(); client.force_login(plain_user); client.get("/preferences/")
    token, _ = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    credential, _ = create_bot_credential(user=plain_user, actor=plain_user, name="bot")
    soft_delete_user(user=plain_user, actor=user, reason="spam")
    soft_delete_user(user=plain_user, actor=user, reason="spam")  # idempotent
    plain_user.refresh_from_db(); token.refresh_from_db(); credential.refresh_from_db()
    assert plain_user.is_deleted
    assert token.revoked_at is not None and credential.revoked_at is not None
    assert not UserSession.objects.filter(user=plain_user, revoked_at__isnull=True).exists()

def test_soft_delete_rejects_self(user):
    admin = make_user(superuser=True)
    with pytest.raises(InvalidUserRights):
        soft_delete_user(user=admin, actor=admin)

def test_admin_action_soft_deletes(admin_client, user, plain_user):
    admin_client.post("/admin/user/wikiuser/", {
        "action": "soft_delete_selected",
        "_selected_action": [plain_user.pk],
        "index": "0",
    })
    plain_user.refresh_from_db()
    assert plain_user.is_deleted
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest apps/user/tests/test_soft_delete.py -q`
Expected: FAIL (service missing).

- [ ] **Step 3: Implement the service, admin action and block option**

`soft_delete_user` requires `change_user_rights`, raises `InvalidUserRights` when `actor.pk == user.pk`, returns immediately for an already-deleted user, and inside `transaction.atomic()` sets `is_deleted=True`, revokes sessions (reason `"account_deleted"`), API tokens and bot credentials, and records `EVENT_ACCOUNT_DELETED`. Add a `soft_delete_selected` admin action that calls the service with `request.user` and a fixed reason, and register `UserSession`, `ApiToken`, `AuthEvent` as read-only admin models (no secrets/hashes displayed). Extend `block_user` with the optional argument and revoke after the block is saved.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest apps/user/tests/test_soft_delete.py apps/user/tests/test_blocks.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/user/services/accounts.py apps/user/services/blocks.py apps/user/admin.py apps/user/tests/test_soft_delete.py apps/user/tests/test_blocks.py
git commit -m "feat(user): add transactional soft deletion and block revocation"
```

---

### Task 13: Documentation, ADR and localization

**Files:**
- Create: `docs/arch/decisions/0024-session-and-credential-lifecycle.md`
- Modify: `docs/arch/decisions/index.md`
- Modify: `docs/apps/user/index.md`
- Modify: `docs/apps/webui/index.md`
- Modify: `docs/apps/api/index.md`
- Modify: `docs/routes/index.md`
- Modify: `docs/arch/mw-feature-survey.md`
- Modify: `CLAUDE.md`
- Modify: `locale/zh_Hans/LC_MESSAGES/django.po`
- Modify: `apps/interface/contracts/messages.json` (generated)

**Interfaces:**
- Consumes: all previous tasks.
- Produces: architecture and app docs that match the shipped behaviour; generated message registry and compiled catalogue in sync.

- [ ] **Step 1: Write the ADR**

Record the two-tier lifetime model, the `UserSession` projection, the private `AuthEvent` store, token lifecycle and the revocation linkage table. Follow the structure of ADR 0023 and link back to the spec.

- [ ] **Step 2: Update docs and the feature survey**

Document the new preferences sections, login checkbox, token endpoints, throttling defaults and soft-deletion service. In `mw-feature-survey.md`, move remember me, session management and bot-password UI to implemented and note the 90-day divergence. Update `CLAUDE.md`'s gaps section and remove statements that sessions/tokens are unimplemented. Update the matching zh_Hans mirrors under `docs/zh-Hans/` where the English page has one (`apps/user/index.md`, `apps/webui/index.md`, `apps/api/index.md`, `routes/index.md`, `arch/decisions/index.md`).

- [ ] **Step 3: Regenerate messages and translate**

Run: `uv run python manage.py extract_interface_messages --check`, then `uv run python manage.py extract_interface_messages` if new keys are missing; add zh_Hans translations for every new string in `locale/zh_Hans/LC_MESSAGES/django.po`; run `uv run python manage.py rebuild_interface_messages --check` and `msgfmt --check locale/zh_Hans/LC_MESSAGES/django.po`.

- [ ] **Step 4: Commit**

```bash
git add docs apps/interface/contracts/messages.json locale/zh_Hans/LC_MESSAGES/django.po CLAUDE.md
git commit -m "docs: document the session and credential lifecycle"
```

---

### Task 14: Full verification and performance budgets

**Files:**
- Modify: `tests/test_performance.py` (new page budgets)
- No production code changes unless verification finds a defect.

**Interfaces:**
- Consumes: every task.
- Produces: a green tree on both database engines' test settings, verified fresh-database migrations and calibrated query budgets.

- [ ] **Step 1: Run the full suite**

Run: `uv run pytest -q`
Expected: all tests pass.

- [ ] **Step 2: Verify a fresh database**

```bash
rm -f /tmp/djanki-session-fresh.sqlite3
DJANGO_DB_PATH=/tmp/djanki-session-fresh.sqlite3 uv run python manage.py migrate --noinput
DJANGO_DB_PATH=/tmp/djanki-session-fresh.sqlite3 uv run python manage.py shell -c \
  "from django.contrib.auth.models import Group; print({g.name: g.permissions.count() for g in Group.objects.all()})"
```
Expected group counts unchanged: `user: 3`, `autoconfirmed: 5`, `sysop: 12`, `interface-admin: 5`, `bot: 4`, `suppress: 2`, `bureaucrat: 2`. Confirm `user_usersession`, `user_authevent` and `user_apitoken` exist via `manage.py showmigrations user`.

- [ ] **Step 3: Calibrate the session/token page budgets**

Add two tests to `tests/test_performance.py` that log in with `force_login`, make one warm-up request (to adopt the session), then assert the query count for `/preferences/?section=sessions` and `?section=tokens` against a measured constant (`measured + 1`). Run them and record the values; if adoption causes one extra query on the first request, the warm-up keeps the budget honest. Do not raise existing budgets.

- [ ] **Step 4: Run all static checks**

```bash
uv run ruff check .
uv run black --check .
uv run mypy apps config
uv run python manage.py check
uv run python manage.py extract_interface_messages --check
uv run python manage.py rebuild_interface_messages --check
uv run python manage.py rebuild_title_bindings --check
uv run python manage.py rebuild_category_bindings --check
uv run python manage.py rebuild_link_bindings --check
msgfmt --check locale/zh_Hans/LC_MESSAGES/django.po
```
Expected: every command exits 0 with no drift.

- [ ] **Step 5: Run the PostgreSQL job if available**

If a `test` settings database is reachable (`DJANGO_SETTINGS_MODULE=config.settings.test` with `DB_*`), run `uv run pytest -q`; otherwise note that CI covers it and do not claim it passed.

- [ ] **Step 6: Commit**

```bash
git add tests/test_performance.py
git commit -m "test: budget the session and token preference pages"
```
