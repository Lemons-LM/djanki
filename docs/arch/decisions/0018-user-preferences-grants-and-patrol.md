# 0018 — User preferences, grant history and revision patrol

- Status: Accepted
- Date: 2026-12-06

## Context

Djanki had the primitives of a user system — a custom user model, append-only blocks,
seeded groups, object-level permission checks and a watchlist — but no way for a
reader to manage their account, no way for an administrator to grant a group from
the browser, and no patrol state for new edits. Recent changes exposed neither the
filters nor the row details that make MediaWiki's page useful.

Three questions had no existing home:

1. Where do typed per-user options live when the project avoids JSON columns?
2. How do time-limited group memberships keep history while Django's `user.groups`
   remains the permission-check source of truth?
3. Is patrol a first-class revision flag or a separate audit table?

## Decision

### Preferences

Add a one-to-one `user.UserPreferences` model with typed columns for interface
language, timezone, signature, email opt-ins, recent-changes defaults, watchlist
defaults and the "changed since last visit" watermark. `get_preferences(user)`
creates the row lazily; `update_preferences()` validates language codes, IANA
timezones and bounded day/row values. Language and timezone are mirrored into the
session at login and on save, so request handling reads the session rather than the
database.

### Grants

Add an append-only `user.GroupGrant` model:

- `user`, `group`, `granted_by`/name, `granted_at`, `expires_at`, `reason`
- `revoked_at`, `revoked_by`/name, `revoke_reason`

Active means not revoked and not expired. `change_user_groups()` is the audited write
path (add/remove/reason/optional expiry) and refuses self-changes and removing the
last active bureaucrat. `sync_user_groups()` derives current membership from active
grants: it adds active groups and removes groups that have grant history but no
active grant, while leaving groups assigned outside the service alone. Sync runs
after every change, on login and through `manage.py sync_user_rights`, so expiry does
not need a per-request query.

### Patrol

Add `Revision.patrolled`, `patrolled_by`/name and `patrolled_at`, plus two model
permissions on `Page`: `core.patrol_revision` and `core.autopatrol_revision`.
`patrol_revision()` is the write path; `create_revision()` marks revisions by an
autopatrolled author as already patrolled. Patrol state is queried directly by recent
changes, history and the API.

## Consequences

- Every preference is validated and queryable without JSON lookups.
- Grant history and expiry survive restarts; current permissions still come from
  Django's group relation, so existing permission checks are unchanged.
- A group assigned through the Django admin is never silently removed by a sync.
- Expired grants stop granting at the next sync (login, rights change or the
  command), not at the exact second of expiry — the same lazy semantics MediaWiki
  uses for group expiry and block/protection expiry.
- Patrol adds two permission bits; the seeded `sysop` group gets both and `bot` gets
  autopatrol. Group counts change accordingly.

## Rejected alternatives

- JSON or key/value preferences: untyped, unvalidated and contrary to the project's
  storage rule.
- Writing `user.groups` directly with only an operation-log row: no expiry model and
  no per-grant history.
- A custom through model on the group M2M: faithful to MediaWiki but invasive for
  `AbstractUser`, the admin and every existing query.
- A separate `Patrol` table: patrol is current state, and the operation log already
  records the action.

## Follow-up

- Partial blocks, `noemail`, talk-page block exceptions and block IDs.
- Notification/email delivery for watchlist changes.
- Change tags and log rows interleaved into recent changes.
