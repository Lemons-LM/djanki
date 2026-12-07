# File Description Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a File-namespace `Page` the description page for every uploaded file, carrying free text, license/description metadata, categories and aliases, with rename sync, `Special:UncategorizedFiles`, a backfill command and serving-safety tests.

**Architecture:** `file.File` stays binary metadata; a same-titled `core.Page` in namespace 6 holds the description (main slot + `properties.file` / `properties.categories` / `properties.titles.aliases`). Upload creates that page transactionally. A new page-title-change callback in `apps.core.projections` keeps `File.title` equal to the description page's primary title for every write path, and `/wiki/File:X` merges file facts with the rendered page. Categories reuse `CategoryBinding` unchanged.

**Tech Stack:** Python 3.12, Django 6, DRF, pytest, django-stubs/mypy, ruff/black, Markdown-v1 renderer.

**Spec:** `docs/superpowers/specs/2026-12-07-file-description-pages-design.md`

## Global Constraints

- No database migration is expected; `file.File` and `core.Page` schemas do not change.
- All writes go through services inside `transaction.atomic()`; every function has a docstring.
- `.gitignore`d local files stay out; commits end with `Co-Authored-By: Claude Code <noreply@anthropic.com>`.
- Renaming a file uses `core.move_page` + `core.edit_page`; `file.move_file` is deprecated and no longer checked.
- Storage keys stay `uploads/<uuid4hex>`; `MEDIA_ROOT` is never web-served in production.
- Formatting: ruff + black at line length 100; `mypy apps config` must pass.
- New `{% ui %}` strings require regenerating `apps/interface/contracts/messages.json`.
- SQLite and PostgreSQL must behave identically; no SQL-side title normalization.
- Tests use the shared factories and `uv run pytest ...` from the repo root.

## Review Focus

- **Property-edit rename:** an ordinary web/API property edit that changes a description page's primary title must rename `File.title` too, not only `move_page`.
- **Failed upload cleanup:** an uploader without `core.edit_page` who supplies page metadata must fail without leaving a `File` row or an orphaned storage object.
- **Legacy files:** a file with no description page must stay downloadable and appear in `Special:UncategorizedFiles`.
- **Aliases:** `[[File:Alias]]` must render the image and attribute file usage to the primary title; alias URLs must 301.
- **Serving safety:** HTML/SVG/PHP-named or HTML-content uploads must never be returned with an active content type.

---

### Task 1: Property schema and page-title change callback

**Files:**
- Modify: `apps/core/services/content.py:120-134`
- Modify: `apps/core/projections.py`
- Modify: `apps/core/services/titles.py:72-140`
- Test: `apps/core/tests/test_file_properties.py` (create)
- Test: `apps/core/tests/test_title_notifications.py` (create)

**Interfaces:**
- Consumes: existing `validate_properties`, `sync_title_bindings`, `_desired_titles`.
- Produces:
  - `validate_properties(value: dict) -> dict` now accepts `value["file"]` as a dict of string values.
  - `register_page_title_handler(name: str, handler: Callable[..., None]) -> None`
  - `notify_page_title_changed(*, page, old_title: str, new_title: str) -> None`
  - `sync_title_bindings(*, page, revision, properties)` calls the notifier when the primary display title changes.

- [ ] **Step 1: Write the failing property test**

```python
# apps/core/tests/test_file_properties.py
import pytest
from apps.core.exceptions import ContentValidationError
from apps.core.services.content import default_properties, validate_properties


def test_validate_properties_accepts_file_metadata():
    props = default_properties("Example.png")
    props["file"] = {"description": "A file", "license": "CC0-1.0", "author": "", "source": ""}
    assert validate_properties(props)["file"]["license"] == "CC0-1.0"


def test_validate_properties_rejects_non_string_file_values():
    props = default_properties("Example.png")
    props["file"] = {"license": 1}
    with pytest.raises(ContentValidationError):
        validate_properties(props)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest apps/core/tests/test_file_properties.py -q`
Expected: FAIL with `ContentValidationError` missing for the non-string case (or the file key treated as unknown and preserved).

- [ ] **Step 3: Implement the `file` object validation in `validate_properties`**

After the `infobox` check, add: if `value.get("file")` is present, require a dict and every present value to be a `str`, else raise `ContentValidationError("properties.file must be an object of strings")`.

- [ ] **Step 4: Run the property test to verify it passes**

Run: `uv run pytest apps/core/tests/test_file_properties.py -q`
Expected: PASS.

- [ ] **Step 5: Write the failing title-notification test**

```python
# apps/core/tests/test_title_notifications.py
import pytest

from apps.core import projections
from apps.core.services.content import copy_properties
from apps.core.services.pages import edit_page
from apps.core.services.revisions import get_revision_state
from tests.factories import make_page, make_user

pytestmark = pytest.mark.django_db


def test_title_handler_receives_primary_rename(monkeypatch):
    calls = []
    monkeypatch.setitem(
        projections._PAGE_TITLE_HANDLERS,
        "test",
        lambda *, page, old_title, new_title: calls.append((old_title, new_title)),
    )
    author = make_user(username="title-author")
    page = make_page(title="Old Name", author=author)
    state = get_revision_state(page.current_revision)
    properties = copy_properties(state["properties"].as_json())
    properties["titles"]["primary"] = "New Name"
    edit_page(
        page_id=page.pk,
        author=author,
        base_revid=page.current_revision_id,
        properties=properties,
    )
    assert calls == [("Old Name", "New Name")]


def test_title_handler_not_called_for_alias_only_change(monkeypatch):
    calls = []
    monkeypatch.setitem(
        projections._PAGE_TITLE_HANDLERS,
        "test",
        lambda *, page, old_title, new_title: calls.append((old_title, new_title)),
    )
    author = make_user(username="alias-author")
    page = make_page(title="Stable Name", author=author)
    state = get_revision_state(page.current_revision)
    properties = copy_properties(state["properties"].as_json())
    properties["titles"]["aliases"] = ["Alt Name"]
    edit_page(
        page_id=page.pk,
        author=author,
        base_revid=page.current_revision_id,
        properties=properties,
    )
    assert calls == []
```

- [ ] **Step 6: Run the tests to verify they fail**

Run: `uv run pytest apps/core/tests/test_title_notifications.py -q`
Expected: FAIL because `_PAGE_TITLE_HANDLERS` and the notifier do not exist.

- [ ] **Step 7: Implement the registry and the notification**

In `apps/core/projections.py` add:

```python
PageTitleHandler = Callable[..., None]
_PAGE_TITLE_HANDLERS: dict[str, PageTitleHandler] = {}

def register_page_title_handler(name: str, handler: PageTitleHandler) -> None:
    """Register a handler for a page primary-title change."""
    _PAGE_TITLE_HANDLERS[name] = handler

def notify_page_title_changed(*, page, old_title: str, new_title: str) -> None:
    """Notify registered handlers after title bindings change."""
    for handler in _PAGE_TITLE_HANDLERS.values():
        handler(page=page, old_title=old_title, new_title=new_title)
```

In `sync_title_bindings`, before the mutation loops, capture the active primary binding's `display_title` (if any) and the desired primary display from `_desired_titles`. After the loops, if both exist and differ, call `notify_page_title_changed(page=page, old_title=old, new_title=new)`.

- [ ] **Step 8: Run the notification and property tests to verify they pass**

Run: `uv run pytest apps/core/tests/test_file_properties.py apps/core/tests/test_title_notifications.py -q`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add apps/core/services/content.py apps/core/projections.py apps/core/services/titles.py apps/core/tests/test_file_properties.py apps/core/tests/test_title_notifications.py
git commit -m "feat(core): validate file properties and notify page title changes"
```

---

### Task 2: Keep `File.title` in sync with the description page

**Files:**
- Create: `apps/file/projections.py`
- Create: `apps/file/services/description.py` (`description_page` only in this task)
- Modify: `apps/file/apps.py`
- Modify: `apps/file/services/files.py:155-190` (`move_file`)
- Modify: `apps/core/services/moves.py:205-212` (reject File-namespace swaps)
- Modify: `apps/core/permissions.py:9-45` (permission mappings)
- Test: `apps/file/tests.py`

**Interfaces:**
- Consumes: `register_page_title_handler`, `notify_page_title_changed` from Task 1; `File`, `TitleConflict`, `move_page`.
- Produces:
  - `sync_file_title(*, page, old_title: str, new_title: str) -> None`, registered under `"file_title"`.
  - `description_page(title: str) -> Page | None` — active primary, non-redirect, non-deleted namespace-6 Page.
  - `move_file(*, file_id, new_title, author)` keeps using page-move/edit rights and moves the description page when present.

- [ ] **Step 1: Write the failing tests**

```python
def _make_file(title: str) -> File:
    return File.objects.create(
        title=title,
        namespace=6,
        storage_key=f"uploads/{title}",
        original_name=title,
        mime_type="text/plain",
        size=1,
        sha1="0" * 40,
    )


def test_property_edit_renames_file_title(user):
    record = _make_file("Doc.txt")
    page = create_page(
        title=record.title,
        namespace=6,
        main_content="",
        author=user,
        properties=default_properties(record.title),
    ).value
    state = get_revision_state(page.current_revision)
    props = copy_properties(state["properties"].as_json())
    props["titles"]["primary"] = "Renamed.txt"
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=page.current_revision_id,
        properties=props,
    )
    record.refresh_from_db()
    assert record.title == "Renamed.txt"


def test_move_file_moves_description_page_and_leaves_redirect(user):
    record = _make_file("Old.txt")
    create_page(title=record.title, namespace=6, main_content="", author=user).value
    moved = move_file(file_id=record.pk, new_title="New.txt", author=user).value
    assert moved.title == "New.txt"
    assert description_page("New.txt") is not None
    assert resolve_title("File:Old.txt").is_redirect
```

Imports for this file's new tests: `from apps.core.services.content import copy_properties, default_properties`,
`from apps.core.services.pages import create_page, edit_page`,
`from apps.core.services.revisions import get_revision_state`,
`from apps.core.services.titles import resolve_title`,
`from apps.file.models import File`,
`from apps.file.services.description import description_page`,
`from apps.file.services.files import move_file, upload_file`.

Also add: a `user`-group member (not superuser) can move a file; a user with no
groups gets `PermissionDenied`; a file without a description page renames only the
`File` row; renaming onto another active file's title raises `TitleConflict`;
`move_page(conflict_policy="swap")` on a File page raises `InvalidTitle`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/file/tests.py -k "renames_file_title or move_file" -q`
Expected: FAIL because the file title never changes and `move_file` still requires `file.move_file`.

- [ ] **Step 3: Implement the handler and the lookup helper**

In `apps/file/projections.py`:

```python
def sync_file_title(*, page, old_title: str, new_title: str) -> None:
    """Rename the File row when its description page's primary title changes."""
```

Rules: no-op when `page.namespace != FILE`, when either title is empty, or when they match. Lock the `File` row by `(namespace=FILE, title=old_title, is_deleted=False)`; no-op when absent. Raise `TitleConflict(details={"title": new_title})` when another active `File` owns `new_title`. Otherwise save `title=new_title`.

In `apps/file/services/description.py` add `description_page(title)` using an active primary `TitleBinding` in namespace 6 and rejecting deleted or redirecting pages.

- [ ] **Step 4: Register the handler and reject File-namespace swaps**

In `apps/file/apps.py::ready`, also call `register_page_title_handler("file_title", sync_file_title)`. In `move_page`, before the conflict-policy swap branch, raise `InvalidTitle("File title swaps are not supported")` when `page.namespace == FILE`.

- [ ] **Step 5: Rewrite `move_file` and the permission mappings**

At the top of `move_file`, replace `require(author, "move_file")` with `require(author, "move")` and `require(author, "edit")`. Keep the existing `File` title-conflict check. If `description_page(file_record.title)` exists, call `move_page(page_id=description.pk, new_title=normalized.display, author=author, base_revid=description.current_revision_id, reason=f"Moved file to {normalized.display}", create_redirect=True)`; the registered handler updates `File.title`, so refresh the record. Otherwise update `File.title` directly as today. Emit `file.moved` in both paths.

In `apps/core/permissions.py`, map `"move_file": "core.move_page"` and `"movefile": "core.move_page"`.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `uv run pytest apps/file/tests.py -k "renames_file_title or move_file" -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add apps/file/projections.py apps/file/services/description.py apps/file/apps.py apps/file/services/files.py apps/core/services/moves.py apps/core/permissions.py apps/file/tests.py
git commit -m "feat(file): sync File titles with description page renames"
```

---

### Task 3: Description-page helpers and upload creation

**Files:**
- Modify: `apps/file/services/description.py` (added by Task 2)
- Modify: `apps/file/services/files.py:45-155`
- Test: `apps/file/tests.py`

**Interfaces:**
- Produces (on top of Task 2's `description_page`):
  - `file_description_properties(file: File) -> dict[str, str]` — the `properties.file` object or `{}`.
  - `file_description_categories(file: File) -> list[str]`.
  - `build_file_properties(properties: dict, *, description: str, license: str, author: str, source: str) -> dict` — copy and set `properties["file"]`.
  - `upload_file(*, uploaded_file, author, title=None, base_revision=None, comment="", main="", description="", license="", author_text="", source="", categories: list[str] | None = None) -> WriteResult[File]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_upload_with_metadata_creates_description_page(user, tmp_path):
    with override_settings(MEDIA_ROOT=tmp_path):
        record = upload_file(
            uploaded_file=SimpleUploadedFile("Guide.txt", b"body"),
            author=user, description="A guide", license="CC-BY-4.0",
            categories=["Manuals"],
        ).value
        page = description_page(record.title)
        assert page is not None
        props = get_revision_state(page.current_revision)["properties"].as_json()
        assert props["file"]["license"] == "CC-BY-4.0"
        assert props["categories"] == ["Manuals"]


def test_upload_without_edit_permission_and_metadata_leaves_nothing(plain_user, tmp_path):
    from django.contrib.auth.models import Permission

    # The user can upload but does not hold core.edit_page.
    plain_user.user_permissions.add(Permission.objects.get(codename="upload_file"))
    with override_settings(MEDIA_ROOT=tmp_path):
        with pytest.raises(PermissionDenied):
            upload_file(
                uploaded_file=SimpleUploadedFile("Denied.txt", b"x"),
                author=plain_user,
                description="nope",
            )
        assert not File.objects.exists()
        assert list(Path(tmp_path).rglob("*.*")) == []
```

Also add: a version upload of an existing file with metadata creates the page when none exists; a second upload leaves an existing description page untouched.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/file/tests.py -k "description_page or upload_without_edit" -q`
Expected: FAIL because the helpers and new arguments do not exist.

- [ ] **Step 3: Add the property helpers to `description.py`**

Read properties through `get_revision_state(page.current_revision)`.
`file_description_properties` returns `properties["file"]` when it is a dict,
else `{}`; `file_description_categories` returns `properties["categories"]` when
it is a list, else `[]`. `build_file_properties` deep-copies via
`copy_properties` and sets `properties["file"]` to a dict containing
`description`, `license`, `author`, `source` (keep empty strings; they are valid).

- [ ] **Step 4: Extend `upload_file`**

Inside the existing transaction, after the `File` row exists and before returning:

1. Compute `wants_metadata = any([main, description, license, author_text, source, categories])`.
2. Resolve `existing = description_page(normalized.display)` and
   `occupied = TitleBinding.objects.filter(namespace=FILE, normalized_title=normalized.key, released_at__isnull=True).exists()`.
3. If `existing is not None`: leave it untouched and continue to the operation emit.
4. If `occupied` (a redirect or alias owns the title): raise
   `TitleConflict(details={"title": normalized.full_title})` when `wants_metadata`;
   otherwise skip page creation.
5. If `author` cannot `edit` (`from apps.core.permissions import can`): raise
   `PermissionDenied` when `wants_metadata`; otherwise skip page creation.
6. Otherwise (title free and author can edit, and the file is new or metadata was
   supplied) build properties with `default_properties(normalized.display)`,
   `categories or []`, and `build_file_properties`, then
   `create_page(title=normalized.display, namespace=FILE_NAMESPACE, main_content=main, author=author, properties=properties, content_model=ContentModel.MARKDOWN, comment=f"Description for {normalized.full_title}")`.

The outer `except Exception` already deletes the stored object on failure, so a permission/conflict error leaves no file.

- [ ] **Step 5: Run the file tests to verify they pass**

Run: `uv run pytest apps/file/tests.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apps/file/services/description.py apps/file/services/files.py apps/file/tests.py
git commit -m "feat(file): create description pages on upload"
```

---

### Task 4: Upload form and API fields

**Files:**
- Modify: `apps/webui/forms.py:46-64`
- Modify: `apps/webui/views/pages.py:407-455` (`upload_view`)
- Modify: `apps/webui/templates/webui/upload.html`
- Modify: `apps/api/serializers/files.py:49-56`
- Modify: `apps/api/views/files.py:22-42`
- Test: `apps/webui/tests.py`
- Test: `apps/api/tests/test_file_description.py` (create)

**Interfaces:**
- Consumes: `upload_file` from Task 3; `split_list` helper.
- Produces:
  - `UploadFileForm` fields `license`, `description`, `author`, `source`, `categories`.
  - `split_list(value: str) -> list[str]` in `apps/webui/forms.py`.
  - `FileUploadSerializer` fields `description`, `license`, `author`, `source`, `categories: list[str]`.

- [ ] **Step 1: Write the failing web test**

Post to `/upload/` with `description`, `license`, `categories="Manuals, Guides"`; follow the redirect and assert the file page contains both the license and a rendered category link. Also assert the upload page HTML contains the license datalist.

- [ ] **Step 2: Write the failing API test**

```python
def test_api_upload_creates_description_page(user, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/v1/files/", {
        "file": SimpleUploadedFile("Api.txt", b"x"),
        "description": "From API", "license": "CC0-1.0", "categories": ["Api Docs"],
    }, format="multipart")
    assert response.status_code == 201
    assert response.data["license"] == "CC0-1.0"
    assert response.data["description"] == "From API"
    assert response.data["categories"] == ["Api Docs"]
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `uv run pytest apps/webui/tests.py -k "upload_with_metadata" apps/api/tests/test_file_description.py::test_api_upload_creates_description_page -q`
Expected: FAIL because the fields do not exist.

- [ ] **Step 4: Implement the form, view, serializer and upload template**

Add `split_list` (splits on commas, strips, drops empties). Pass the fields through `upload_file` (`categories=split_list(...)`). In the API serializer use `serializers.ListField(child=serializers.CharField(max_length=255), required=False)`. Add the datalist and inputs to `upload.html`.

- [ ] **Step 5: Add the `FileSerializer` summary fields**

Add `description`, `license`, `categories` as `SerializerMethodField`s backed by one cached `file_description_properties(obj)` lookup per serializer instance (cache by `obj.pk`). Return `""`/`""`/`[]` when absent.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `uv run pytest apps/webui/tests.py -k "upload" apps/api/tests/test_file_description.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add apps/webui/forms.py apps/webui/views/pages.py apps/webui/templates/webui/upload.html apps/api/serializers/files.py apps/api/views/files.py apps/webui/tests.py apps/api/tests/test_file_description.py
git commit -m "feat(webui,api): accept file description metadata on upload"
```

---

### Task 5: Render description pages

**Files:**
- Modify: `apps/webui/views/pages.py:100-207` (`page_view`) and `:287-315` (`_file_view`)
- Modify: `apps/webui/templates/webui/file.html`
- Test: `apps/webui/tests.py`

**Interfaces:**
- Consumes: `description_page`, `file_description_properties`, `file_description_categories` (Task 3).
- Produces: `_file_page_response(request, page, revision, state, canonical_title) -> HttpResponse`, used by `page_view` for namespace 6.

- [ ] **Step 1: Write the failing tests**

- Upload with license/description/categories and body `**Hello**`; GET `/wiki/File:Doc.txt`; assert `CC-BY-4.0`, `A guide`, `<strong>Hello</strong>`, and a `href="/wiki/Category:Manuals"` link.
- Create a `Page` in namespace 6 with no `File` record; GET `/wiki/File:Only Page.png`; assert the "No file uploaded" notice and the rendered body.
- Legacy: create a `File` row directly (`File.objects.create`, no description page) and GET `/wiki/File:Legacy.txt`; assert the facts and the "Create description" edit link.
- Deleted description page: `delete_page` the description page, then GET
  `/wiki/File:Doc.txt`; assert the facts view is still served and the file is
  downloadable (no 404).

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/webui/tests.py -k "file_description_page or file_page_without_file or legacy_file_facts" -q`
Expected: FAIL because namespace-6 pages render as ordinary pages and the legacy view has no create link.

- [ ] **Step 3: Implement `_file_page_response` and the branch**

After `canonical_title` is computed in `page_view`, if `page.namespace == FILE`, call the helper. The helper:
- loads `File` by exact canonical display title (`is_deleted=False`);
- expands templates and renders main through the existing Markdown/wikitext pipeline with `image_url_map`;
- builds `file_info` from `state["properties"].get("file", {})` and category rows from `categories` (normalize each with `normalize_title(raw, CATEGORY)`);
- renders `webui/file.html` with `has_page=True`, `file`, `download_url` (when present), `content`, `page`, `revision`, `can_edit`, `edit_url`, `watching`, `watch_action`, `category_rows`, `file_info`.

Keep `_file_view` for the no-Page case: add `has_page=False`, `can_create=can(request.user, "edit")`, `create_url=wiki_edit_url(normalized.full_title)`.

- [ ] **Step 4: Update `file.html`**

Render facts, the `file_info` rows (Description/License/Author/Source when non-empty), `content|safe`, category links, Edit/History/Watch actions, and the "No file uploaded" notice when `file` is empty. Use `{% ui %}` keys for new strings.

- [ ] **Step 5: Run the web tests to verify they pass**

Run: `uv run pytest apps/webui/tests.py -k "file_description_page or file_page_without_file or legacy_file_facts or deleted_file_description" -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apps/webui/views/pages.py apps/webui/templates/webui/file.html apps/webui/tests.py
git commit -m "feat(webui): render file description pages with facts and body"
```

---

### Task 6: Edit file pages and aliases

**Files:**
- Modify: `apps/webui/forms.py:15-44` (`EditPageForm`)
- Modify: `apps/webui/views/pages.py:207-266` (`edit_view`) and `:379-408` (`_missing_edit_view`)
- Modify: `apps/webui/templates/webui/edit.html`
- Test: `apps/webui/tests.py`

**Interfaces:**
- Consumes: `build_file_properties` (Task 3), `split_list` (Task 4), existing `edit_page`/`create_page`.
- Produces: `EditPageForm` fields `description`, `license`, `author`, `source`, `categories`, `aliases`, all optional.

- [ ] **Step 1: Write the failing tests**

- Create a file + description page as an ordinary group member
  (`member = make_user(username="file-editor"); member.groups.add(Group.objects.get(name="user"))`,
  then `client.force_login(member)`): edit `/edit/File:Doc.txt` with
  `aliases="Doc Alias"`, `license="CC0-1.0"`, new main text; assert the revision
  has both slots updated, `File.title` unchanged, and `/wiki/File:Doc_Alias`
  returns 301 to `/wiki/File:Doc.txt`.
- Property-only edit (unchanged main) creates a new revision and updates `properties.file.license`.
- Creating a description page through `/edit/File:New.txt` for an existing file sets aliases and categories.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/webui/tests.py -k "edit_file_page or file_alias_redirect or create_file_description" -q`
Expected: FAIL because the form has no extra fields and `edit_view` ignores properties.

- [ ] **Step 3: Implement the form and editing**

On GET, prefill the new fields from the current properties for namespace 6. On
POST for namespace 6, copy the current properties and set `titles.aliases`,
`categories` and the `file` object from the form; call `edit_page(main=...,
properties=properties, ...)`. Catch `TitleConflict` and `InvalidTitle` and show a
form error. Apply the same merge to `_missing_edit_view` creation. Render the
extra fields in `edit.html` only when the view passes `file_page=True` in the
`_render_edit_form` context.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest apps/webui/tests.py -k "edit_file_page or file_alias_redirect or create_file_description" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/webui/forms.py apps/webui/views/pages.py apps/webui/templates/webui/edit.html apps/webui/tests.py
git commit -m "feat(webui): edit file metadata and aliases on the description page"
```

---

### Task 7: Resolve aliases and redirects for inclusion and usage

**Files:**
- Create: `apps/file/services/names.py`
- Modify: `apps/file/services/files.py:211-240` (`image_url_map`)
- Modify: `apps/file/services/usage.py:34-58` (`_desired_usage`)
- Test: `apps/file/tests.py`
- Test: `apps/webui/tests.py`

**Interfaces:**
- Produces: `resolve_file_names(names: list[str]) -> dict[str, File]` keyed by the normalized namespace-6 key of each input name.
- Consumers: `image_url_map`, `_desired_usage`, MediaWiki `_file_query` (Task 10).

- [ ] **Step 1: Write the failing tests**

- Upload `Primary.png`, create a description page with alias `Alias.png`, create a page whose body is `[[File:Alias.png]]`; render `/wiki/Page` and assert an `<img>` for the download URL.
- After the same setup, assert the active `FileUsageBinding` for that page has `normalized_title` equal to the primary key (not the alias key).
- Upload `Moved.png`, move its description page to `New.png` (redirect left), and assert `[[File:Moved.png]]` still renders.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/file/tests.py apps/webui/tests.py -k "alias or redirect" -q`
Expected: FAIL because image lookup uses exact titles only.

- [ ] **Step 3: Implement `resolve_file_names`**

Normalize inputs; collect keys. Query active namespace-6 `TitleBinding`s for those keys with `select_related("page", "page__redirect_target")`. Follow redirect chains up to five hops. Collect the final page ids, fetch their active primary bindings, then fetch `File` rows by those display titles (`is_deleted=False`). For keys with no binding, fall back to `File.objects.filter(title=<normalized display>)` so legacy files still resolve. Return input key → `File`.

- [ ] **Step 4: Use the resolver in both consumers**

`image_url_map`: for each raw parsed image name, add the URL under both the raw name (as the renderer looks it up) and the primary `File.title`.

`_desired_usage`: for each parsed image name, prefer the resolved `File.title` key/display; keep the original normalized key/display when nothing resolves (wanted-file listings depend on that).

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run pytest apps/file/tests.py apps/webui/tests.py -k "alias or redirect" -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apps/file/services/names.py apps/file/services/files.py apps/file/services/usage.py apps/file/tests.py apps/webui/tests.py
git commit -m "feat(file): resolve file aliases and redirects for inclusion and usage"
```

---

### Task 8: `Special:UncategorizedFiles`

**Files:**
- Modify: `apps/special/services/catalog/files.py`
- Test: `apps/special/tests.py`

**Interfaces:**
- Consumes: `File`, `CategoryBinding`, `TitleBinding`, `file_key`.
- Produces: `UNCATEGORIZED_FILES` listing with slug `uncategorized-files`, registered in `CATALOG`.

- [ ] **Step 1: Write the failing tests**

Upload three files: one with a categorized description page (excluded), one with
an uncategorized description page (included), and one with no description page
(included). GET `/special/uncategorized-files/` and assert the two expected titles
are present and the categorized one is absent.

Also GET `/wiki/Category:Manuals` and assert the categorized file title appears in
the member list (file pages are ordinary category members).

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest apps/special/tests.py -k uncategorized_files -q`
Expected: FAIL with 404.

- [ ] **Step 3: Implement the listing**

Add `Column("title", "File", "file")`, section `files`, empty message "Every file has a category." Source: build `categorized_page_ids` from active `CategoryBinding` rows whose page namespace is 6; map them to primary `TitleBinding` normalized keys; return active `File` rows whose `file_key(title)` is not in that set, ordered by title/pk. Row uses `_file_cell`.

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest apps/special/tests.py -k "uncategorized_files or category_lists_file" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special/services/catalog/files.py apps/special/tests.py
git commit -m "feat(special): add uncategorized files listing"
```

---

### Task 9: `backfill_file_pages` command

**Files:**
- Create: `apps/file/management/commands/backfill_file_pages.py`
- Test: `apps/file/tests.py`

**Interfaces:**
- Produces: `Command` with `--user`, `--dry-run`, `--check`.
- `--check` writes nothing, prints missing-file-page and orphan-page lines, and raises `CommandError` when anything is found.
- `--dry-run` prints what would be created and writes nothing.

- [ ] **Step 1: Write the failing tests**

- Run the command with `--user alice` on two files without pages; assert two pages exist and a second run creates none.
- Run with `--dry-run`; assert no pages exist.
- Create a namespace-6 page with no file and run `--check`; assert `CommandError` and that no rows changed.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/file/tests.py -k backfill_file_pages -q`
Expected: FAIL because the command does not exist.

- [ ] **Step 3: Implement the command**

Resolve the actor from `--user` (username) or the earliest active superuser; raise `CommandError` when none. For each active `File` with no `description_page`, create one with `default_properties`, empty Markdown main, and standard `file`/`categories`; count creations. In `--check`, additionally list non-redirect namespace-6 pages with no matching active `File` and raise `CommandError` if any issue exists. Skip redirected/orphan pages in creation.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest apps/file/tests.py -k backfill_file_pages -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/file/management/commands/backfill_file_pages.py apps/file/tests.py
git commit -m "feat(file): add backfill_file_pages command"
```

---

### Task 10: MediaWiki adapter parity for File pages

**Files:**
- Modify: `apps/api/mediawiki/views.py:141-200` (`_query`) and `:200-236` (`_file_query`)
- Test: `apps/api/tests/test_file_description.py`

**Interfaces:**
- Consumes: `resolve_file_names` (Task 7), `description_page`/`file_description_properties` (Task 3).
- Produces: File-title queries merge page props with file props; missing description pages return `missing`; `prop=imageinfo` accepts aliases.

- [ ] **Step 1: Write the failing tests**

- `prop=imageinfo|categories` on a file with a description page carrying a category returns both `imageinfo` and the category row.
- `prop=categories` on a file with no description page returns a page entry with `missing` (no 404).
- `prop=imageinfo` on an alias title returns the primary file's info.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest apps/api/tests/test_file_description.py -k mediawiki -q`
Expected: FAIL.

- [ ] **Step 3: Implement the merge**

In `_query`, catch `PageNotFound` for namespace 6 and return `{"query": {"pages": {"-1": {"ns": 6, "title": ..., "missing": ""}}}}` when the request only asks for page-derived props. In `_file_query`, resolve the description page (if any) and add `categories` (via `_category_rows`), `info` url fields, and `missing` when absent; keep `imageinfo`/`fileusage` file-only. Resolve alias titles through `resolve_file_names` before the `File` lookup.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest apps/api/tests/test_file_description.py -k mediawiki -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/mediawiki/views.py apps/api/tests/test_file_description.py
git commit -m "feat(api): expose file description categories in MediaWiki queries"
```

---

### Task 11: Storage serving-safety hardening

**Files:**
- Modify: `config/settings/base.py:25-31` (security settings)
- Modify: `config/settings/prod.py`
- Test: `apps/api/tests/test_file_description.py`

**Interfaces:**
- Produces: explicit `SECURE_CONTENT_TYPE_NOSNIFF = True`.

- [ ] **Step 1: Write the failing test**

Upload `.html`, `.svg` and `.php`-named files whose bytes are HTML. For each, GET `/api/v1/files/{id}/` and `/api/v1/files/{id}/inline/`; assert `Content-Disposition` starts with `attachment` and the content type is `application/octet-stream`; assert `X-Content-Type-Options: nosniff` is present on the response.

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest apps/api/tests/test_file_description.py -k serving_safety -q`
Expected: FAIL if the header is absent or a non-allowlisted type is served inline.

- [ ] **Step 3: Implement the setting and any missing guard**

Add `SECURE_CONTENT_TYPE_NOSNIFF = True` to `base.py` and `prod.py`. Confirm `FileInlineMediaView` returns `application/octet-stream` + attachment for anything outside the raster allowlist; fix it if the test shows otherwise.

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest apps/api/tests/test_file_description.py -k serving_safety -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add config/settings/base.py config/settings/prod.py apps/api/tests/test_file_description.py
git commit -m "feat(security): pin nosniff and cover file serving safety"
```

---

### Task 12: Documentation, ADR and full verification

**Files:**
- Create: `docs/arch/decisions/0021-file-description-pages.md`
- Modify: `docs/apps/file/index.md`, `docs/apps/webui/index.md`, `docs/apps/special/index.md`, `docs/apps/api/index.md`, `docs/apps/user/index.md`, `docs/routes/index.md`
- Modify: `docs/todo.md`, `docs/arch/mw-feature-survey.md`
- Regenerate: `apps/interface/contracts/messages.json`

**Interfaces:**
- Consumes: everything above.
- Produces: a documented, green branch.

- [ ] **Step 1: Write ADR 0021**

Record: description pages are namespace-6 Pages; `File` remains binary metadata; the title invariant and its callback; categories reuse `CategoryBinding`; rename uses page-move rights (`file.move_file` deprecated); storage stays opaque UUID keys with attachment serving.

- [ ] **Step 2: Update app and route docs**

Document the upload fields, the file page rendering/editing flow,
`Special:UncategorizedFiles`, `backfill_file_pages [--dry-run|--check]`,
alias/redirect resolution, the deprecated permission (including the `file.File`
permission table in `docs/apps/user/index.md`), and the operational note that
`rebuild_file_usage` reconciles pre-existing usage rows after a bulk file rename.
Remove file categories from `docs/todo.md`; update the feature survey's deferred
list.

- [ ] **Step 3: Regenerate interface messages**

Run: `uv run python manage.py extract_interface_messages`
Then verify: `uv run python manage.py extract_interface_messages --check`
Expected: no diff.

- [ ] **Step 4: Run the full gate**

```bash
uv run pytest
uv run ruff check .
uv run black --check .
uv run mypy apps config
uv run python manage.py rebuild_title_bindings --check
uv run python manage.py rebuild_category_bindings --check
uv run python manage.py rebuild_file_usage --check
```

Expected: all pass (or the rebuild checks report only pre-existing drift; document any).

- [ ] **Step 5: Commit**

```bash
git add docs apps/interface/contracts/messages.json
git commit -m "docs: document file description pages and uncategorized files"
```

---

## Self-Review Notes

- Every spec section maps to a task: property schema (Task 1), title invariant
  and rename semantics (Tasks 1–2), upload (Tasks 3–4), rendering/delete
  fallback (Task 5), editing/aliases (Task 6), alias inclusion and usage
  (Task 7), categories/special (Task 8), backfill/check (Task 9), adapter
  (Task 10), storage (Task 11), docs (Task 12).
- The Review Focus lines each have a test: property-edit rename (Task 2),
  failed-upload cleanup (Task 3), legacy files (Tasks 5 and 8), aliases
  (Task 7), serving safety (Task 11).
- `file.move_file` is no longer required by `move_file`; the Task 2 service
  tests and Task 6 web tests exercise an ordinary `user`-group member.
- Existing file-usage rows are reconciled by `rebuild_file_usage` after bulk
  renames; this is documented rather than silently rewritten in the move
  transaction.
