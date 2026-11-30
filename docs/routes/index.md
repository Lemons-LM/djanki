# Routes

## Implemented routes

See [API app](../apps/api/index.md) for request/response details.

| Method | Path |
| --- | --- |
| GET/POST | `/api/v1/pages/` |
| GET | `/api/v1/recent-changes/` |
| GET/DELETE | `/api/v1/pages/{id}/` |
| POST | `/api/v1/pages/{id}/edit` |
| GET | `/api/v1/pages/{id}/revisions/` |
| POST | `/api/v1/pages/{id}/restore` |
| POST | `/api/v1/pages/{id}/move` |
| POST | `/api/v1/pages/{id}/protect` |
| GET | `/api/v1/revisions/{revid-or-slug}/` |
| GET | `/api/v1/revisions/{revid-or-slug}/slots/` |
| GET | `/api/v1/titles/?title=...&namespace=0` |
| GET | `/api/v1/titles/bindings/?title=...` |
| GET | `/api/v1/categories/members/?title=...&namespace=14` |
| GET | `/api/v1/categories/bindings/?title=...&namespace=14` |
| POST | `/api/v1/users/{id}/block` |
| POST | `/api/v1/users/{id}/unblock` |
| GET | `/api/v1/users/{id}/blocks/` |
| POST | `/api/v1/blocks/` |
| POST | `/api/v1/blocks/lift` |
| GET | `/api/v1/blocks/ip/?ip=...` |
| GET | `/api/v1/revisions/{revid-or-slug}/diff/?against=...` |
| GET | `/api/v1/namespaces/` |
| GET/POST | `/api.php` |
| GET | `/wiki/{title}` |
| GET | `/api/schema/`, `/api/docs/` |

`{revid-or-slug}` accepts a decimal global revid or `p{page_id}-r{page_rev_number}`.

## Planned (web UI enhancements)

The initial page route and canonical redirects are implemented. Wikitext rendering,
revision permalinks, `oldid` URLs, editing controls and navigation remain future work.
