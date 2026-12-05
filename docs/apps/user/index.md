# User App

`apps/user` owns the custom user model, groups and permission seeding. See
[ADR 0005](../../arch/decisions/0005-permission-ownership-and-object-checks.md).

## WikiUser

`WikiUser(AbstractUser)` adds:

- `phone`, `real_name`
- `is_deleted`, `last_used_ip`
- `is_currently_blocked` property
- `BotCredential` records, hashed passwords, expiry/revocation state and last use

Block state is not stored on the user. It lives in the append-only `Block` model and
is derived through `Block.active_for(user)`.

## Blocks

`Block` stores:

- `target`, `blocked_by` / `blocked_by_name`, `reason`
- optional `target_ip` or `target_range` for IP/range blocks
- `start_at`, `expires_at` (`None` = indefinite)
- lift fields: `unblocked_at`, `unblocked_by` / name, `unblock_reason`
- `autoblock`, `autoblock_source`, `soft`, `no_create`, `is_deleted`, `created_at`

A block is active when it is not lifted/deleted, has started and has not expired.
`block_user()` creates a new history row; `unblock_user()` lifts every active block and
returns the count. Both require the corresponding `user.block_user` /
`user.unblock_user` permission. Blocking yourself, blocking a deleted user, or setting
a past expiry raises `InvalidBlock`.

Authenticated session and token requests update `WikiUser.last_used_ip` from
`REMOTE_ADDR`. A user block with `autoblock=True` creates a linked, soft IP block for
that address; it allows safe reads and rejects write methods. Lifting the user block
also lifts its derived block. Hard IP/range blocks continue to reject anonymous
traffic on all methods.

API:

- `POST /api/v1/users/{id}/block`
- `POST /api/v1/users/{id}/unblock`
- `GET /api/v1/users/{id}/blocks/`
- `POST /api/v1/bot-credentials/` issues one generated secret to a bot-enabled user
- `DELETE /api/v1/bot-credentials/{credential_uuid}/` revokes a secret

Bot passwords are sent as `Authorization: Bot <credential-uuid>:<secret>`. The
secret is generated server-side, displayed only in the creation response, and stored
only as a Django password hash. Credential management requires
`user.change_user_rights`; the target user must hold `user.bot`.

OAuth2 access tokens use RFC 7662-style introspection. Configure
`DJANKI_OAUTH2_INTROSPECTION_URL`, `DJANKI_OAUTH2_CLIENT_ID`, and
`DJANKI_OAUTH2_CLIENT_SECRET` together. Production settings require an HTTPS
introspection URL; only active tokens mapped by `username` or `preferred_username`
to an existing, active Djanki account authenticate. Local Djanki permissions remain
authoritative after authentication.

The old inline fields (`is_blocked`, `block_page`, `block_date_start`,
`block_date_end`) were removed.

## Permission ownership

| Model | Permissions |
| --- | --- |
| `core.SiteConfig` | `read`, `edit_interface`, `edit_content_model`, `import_data`, `export_data` |
| `core.Page` | `edit_page`, `move_page`, `protect_page`, `suppress_page` |
| `file.File` | `upload_file`, `move_file`, plus Django's built-in `delete_file` |
| `user.WikiUser` | `block_user`, `unblock_user`, `change_user_rights`, `send_email`, `bot` |

Django also creates the standard `add_*`, `change_*`, `delete_*`, `view_*`
permissions. Page deletion uses the built-in `core.delete_page`.

## Groups

`apps/user/groups.py` defines:

| Group | Permissions |
| --- | --- |
| `user` | read, edit, move |
| `autoconfirmed` | user + send_email, upload_file |
| `sysop` | read, edit, move, delete, protect, import, export, block, unblock |
| `interface-admin` | read, edit_interface, edit_content_model |
| `bot` | read, edit, bot |
| `suppress` | read, suppress_page |
| `bureaucrat` | read, change_user_rights |

Groups are seeded by a `post_migrate` receiver and can be rerun with:

```bash
uv run python manage.py seed_groups
```

Seeding is idempotent and replaces each group's permission set, so stale assignments
are removed.

Self-service registration (`register_user`) adds every new account to the `user`
group inside the same transaction, so it can read and edit immediately. Accounts
created through the admin, shell or another service start with no group unless one
is assigned explicitly.

## Object-level checks

`apps/core/permissions.py` provides `can(user, action, page=None)` and `require(...)`.
They combine:

- the global Django permission;
- account state (anonymous, inactive, deleted, currently blocked);
- page protection level (`open`, `autoconfirmed`, `sysop`);
- deleted/suppressed page visibility;
- `SiteConfig.anonymous_read` for anonymous reads.

Write services call `require()`. API permission classes call `can()` for early
rejection; the service check remains authoritative.

## Tests

```bash
uv run pytest apps/user/tests -q
```

Tests cover group seeding/idempotency, block/unblock, expiry, self-block rejection and
permission checks.


## Watchlist

`user.Watch` stores one row per `(user, page)`. `apps.user.services.watchlist` exposes
`watch_page`, `unwatch_page`, `is_watching` and `watchlist_pages`; the latter filters
through the core visibility rules so deleted/suppressed pages never appear.

- REST: `POST/DELETE /api/v1/pages/{id}/watch`, `GET /api/v1/watchlist/`.
- MediaWiki: `action=watch` (with `unwatch=true`) and `list=watchlist`.
- Web UI: a Watch/Unwatch button on pages and `/watchlist/`.


## Registration and sign-in

`apps.user.services.accounts.register_user` creates an account inside
`transaction.atomic()` and refuses when:

- `SiteConfig.open_registration` is false (registration closed by the site);
- the username is empty, longer than 150 characters, or already taken
  (case-insensitive);
- the password is shorter than `MIN_PASSWORD_LENGTH` (8).

The service never starts a session. The browser views in
`apps.webui.views.accounts` authenticate afterwards:

| Route | Behaviour |
| --- | --- |
| `GET/POST /login/` | Renders `LoginForm`, authenticates, and redirects to a safe `next` (off-host targets are ignored) or `/`. |
| `POST /logout/` | Ends the session; GET returns 405 so a link cannot sign a reader out. |
| `GET/POST /register/` | Renders `RegisterForm`, calls `register_user`, then signs the new account in. A closed site renders the page with an explanation and creates nothing. |

No email round-trip is performed: the wiki has no verification mailer, so password
length is the only enforced policy, and the form is the only self-service path.
Administrators can still create accounts through the Django admin.
