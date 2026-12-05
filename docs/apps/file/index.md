# File App

The file app stores uploaded content through Django's configured storage backend and
keeps immutable `FileRevision` metadata. Current storage keys are random and never
derived from user-controlled names. Downloads use `application/octet-stream` and
`Content-Disposition: attachment`.

## Model

`file.File` stores:

- `title`, `namespace` (default 6), `storage_key`, `original_name`, `mime_type`
- `size`, `sha1`, `uploaded_by`, `is_deleted`, `created_at`

`file.FileRevision` stores the content key and metadata for every upload version.
Replacing an existing title requires the current `base_revision`; stale uploads
return a conflict and remove the uncommitted storage object.

`file.FileUsageBinding` is a rebuildable projection of `[[File:...]]` /
`[[Image:...]]` links in each page's current main slot, with release history. The
synchronizer dispatches on the content model: wikitext uses parse-v1 facts,
Markdown uses markdown-parser facts. The file app registers its synchronizer with
`apps.core.projections`; page delete releases active uses and restore
re-synchronizes them. Use `rebuild_file_usage [--check]` to reconcile or report
drift.

`Meta.permissions` adds `upload_file` and `move_file`; Django provides the built-in
`delete_file` and `view_file` permissions.

## Scope

- `POST /api/v1/files/` accepts multipart `file`, optional `title`, optional
  `base_revision` and `comment`.
- `GET /api/v1/files/{id}/` downloads a live file subject to the site's read policy.
- `GET /api/v1/files/{id}/revisions/` returns immutable metadata history.
- `POST /api/v1/files/{id}/move` renames a file using `file.move_file`.
- Uploads are limited by `MAX_FILE_UPLOAD_BYTES` (20 MiB by default); production
  deployments should configure a durable storage backend and an appropriate limit.
