# 0024 — Session and credential lifecycle

- Status: Accepted
- Date: 2026-12-09
- Spec: `docs/superpowers/specs/2026-12-09-session-security-design.md`

## Context

Sign-in used plain Django defaults: every session was a 14-day persistent cookie with
no "remember me" choice and no idle timeout, devices were invisible to their owner,
revocation existed only as "delete a row from `django_session`", and
`rest_framework.authtoken` issued one non-expiring token per account. The feature
survey listed remember-me as implemented even though the checkbox did not exist.

A public wiki needs two login tiers, server-enforced lifetimes, per-device visibility
and revocation, expiring API tokens, and an audit trail that does not leak IP
addresses. `special.OperationLog` could not hold that trail: `/api/v1/operations/`
serves it anonymously under `SiteConfig.anonymous_read` and serializes `details`.

## Decision

1. **Django stays authoritative.** Sessions remain `django.contrib.sessions` rows; the
   auth pipeline is unchanged. Deleting the Django session row is revocation.
2. **Two login tiers.** Unchecked sign-in gets a browser-session cookie with a 12-hour
   idle timeout and a 24-hour absolute lifetime. "Keep me signed in" gets a 30-day idle
   timeout and a 90-day absolute lifetime. Idle and absolute deadlines are enforced by
   `SessionSecurityMiddleware` from `_us_*` session keys, so enforcement does not depend
   on cookie flags and costs no query per request.
3. **`UserSession` projection.** One row per browser session records device label, IP,
   user agent, remember flag, created/last-seen/expiry and revocation state. It is keyed
   by `session_key`; the key itself is never rendered, logged or sent to a template.
   Device activity writes `last_seen_at` at most once per touch interval.
4. **Private `AuthEvent` store.** Login, failure, throttle, logout, expiry, revocation,
   password-change, token and bot-credential events go to `user.AuthEvent`, which has no
   public serializer or route. `identifier_hash` (SHA-256 of the casefolded identifier)
   drives throttling; raw identifiers are kept only as a display label. Audit writes use
   a nested savepoint, so a failed audit never poisons the caller's transaction.
5. **Revocation linkage.** Password change re-keys the current `UserSession` row after
   Django's `cycle_key()` and revokes the others; password reset revokes every session
   and first-party API token; `soft_delete_user` revokes sessions, API tokens and bot
   credentials in one transaction. Bot passwords survive password changes, matching
   MediaWiki. Blocking revokes sessions only when
   `DJANKI_REVOKE_SESSIONS_ON_BLOCK=True`.
6. **`ApiToken` replaces `rest_framework.authtoken`.** Tokens carry a label, expiry
   (180 days by default, 365 maximum), last-used timestamp and revocation state; owners
   can create, rotate and revoke them in preferences and through `/api/v1/tokens/`.
   `Authorization: Token` is unchanged. A guarded data migration copies legacy rows and
   gives them a full lifetime from the migration date; the legacy table is left in place
   for manual cleanup.
7. **Self-service credentials.** Users with `user.bot` can create and revoke their own
   bot passwords; provisioning another account still requires
   `user.change_user_rights`.
8. **Throttling.** Failed sign-ins are counted per identifier over 15 minutes (limit 10);
   password-reset requests are recorded for every identifier, known or not, and capped at
   5 per hour without changing the response page.
9. **Notifications.** A sign-in from an unseen `(device, IP)` pair can email a confirmed
   address, at most once per hour, and never blocks sign-in.
10. **No forced logout on deploy.** The cookie keeps Django's `sessionid` name; sessions
    created before the deploy are adopted with the default tier on their next request.

## Consequences

- Sessions become observable and revocable without replacing Django's auth pipeline.
- The default tier is deliberately short for a public site; both tiers are settings.
- `AuthEvent` grows with sign-in volume. It is indexed for throttle counts and owner
  history, and never enters the public operation-history API.
- The API token table becomes a first-party model with a migration path; clients keep
  the same header and scheme.
- The Django admin is not mounted in this project's URLconf, so the `soft_delete_selected`
  admin action ships for deployments that mount it; the service is the tested path.
- Operational cleanup adds `manage.py prune_user_sessions` beside `clearsessions`.

## Rejected alternatives

- **MediaWiki parity only** (180-day remember cookie, no device list): too little
  visibility and no revocation.
- **Custom session backend or custom auth pipeline**: duplicates Django behaviour and
  breaks the existing auth tests and admin integration.
- **Audit in `OperationLog`**: leaks IP and device metadata through a public endpoint.
- **Passkeys/2FA/risk scoring**: an identity-provider project, still out of scope.

## Follow-up

- Per-IP sign-in throttling and login rate limits at the gateway.
- Session revocation fan-out if the session store moves to a cache-backed backend.
- Optional admin/sysop view of other accounts' auth events under an explicit right.
