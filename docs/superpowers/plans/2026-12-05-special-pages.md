# Special Pages and Link-Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the `/special/` page suite, the rebuildable link/external-link projections that feed it, Markdown link facts, and permission-gated maintenance actions.

**Architecture:** Extend the parser boundary with Markdown facts and wikitext external links; write two projection tables in the existing revision transaction; render ~40 declarative listings through one generic view plus five bespoke pages; run maintenance commands in-process behind `core.import_data`.

**Tech Stack:** Django 6, DRF, markdown-it-py, Rust parser service (zero external deps), pytest, mypy, ruff/black.

**Spec:** `docs/superpowers/specs/2026-12-05-special-pages-design.md`

## Global Constraints

- Python >= 3.12, Django >= 6.0.3; line length 100; `ruff check .`, `black .`, `mypy apps config`, `uv run pytest` with 85% coverage.
- Every function has a docstring; any code change is documented under `docs/` in the same task.
- All writes go through services inside `transaction.atomic()`; listings are read-only.
- Projection rows are never deleted; `released_at IS NULL` means active.
- SQLite and PostgreSQL must behave identically; no SQL-side title normalization.
- `base_revid` and `WriteResult` conventions stay unchanged.
- Parser and search stay behind versioned contracts; additive fields are allowed, re-typing is not.

## Review Focus

- Markdown pages containing `[[...]]`, `{{...}}` and `[text](https://…)` — these must be captured even though the fact parser grew up wikitext-only.
- Link targets with `#fragment`, a leading `:`, or the `Image:` alias — wrong handling silently empties wanted/broken reports.
- Redirects added, retargeted or removed by editing `properties.redirect` — listings must follow the FK.
- Deleted/suppressed pages and revisions must not leak through any listing or link report.
- Maintenance actions must reject GET, non-`core.import_data` callers, and GC without confirmation, and log exactly one audit row per run.

---

### Task 1: Parser facts in Python

**Files:**
- Modify: `apps/core/services/parser.py`
- Modify: `apps/parser/engine.py`
- Test: `apps/parser/tests.py`

**Interfaces:**
- Consumes: `ParsedWikitext`, `register_wikitext_parser`, `normalize_title` conventions.
- Produces:
  - `ParsedWikitext.external_links: list[str]`
  - `ParsedMarkdown(link_targets: list[str], template_targets: list[str], external_links: list[str])`
  - `WikitextParser.parse_markdown(self, markdown: str) -> ParsedMarkdown`
  - `parse_markdown_facts(markdown: str) -> ParsedMarkdown`
  - `MARKDOWN_PARSE_CONTRACT_NAME = "markdown-parser"`, `MARKDOWN_PARSE_CONTRACT_VERSION = 1`

- [ ] **Step 1: Write failing tests in `apps/parser/tests.py`**

```python
def test_wikitext_external_links_are_absolute_http_only():
    parsed = parse_wikitext("See [https://example.com Example] and [ftp://x y]")
    assert parsed.external_links == ["https://example.com"]


def test_markdown_facts_extract_wikilinks_transclusions_and_external_links():
    facts = parse_markdown_facts("See [[Foo|label]], {{Bar}} and [site](https://example.com).")
    assert facts.link_targets == ["Foo"]
    assert facts.template_targets == ["Bar"]
    assert facts.external_links == ["https://example.com"]


def test_markdown_facts_skip_images_relative_links_fragments_and_mailto():
    facts = parse_markdown_facts(
        "![alt](https://img.example/x.png) [rel](/wiki/Foo) [frag](#here) "
        "[mail](mailto:a@b) <https://auto.example>"
    )
    assert facts.external_links == ["https://auto.example"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/parser/tests.py -k "external_links or markdown_facts" -q`
Expected: FAIL with `AttributeError` / `ImportError` for `parse_markdown_facts` and `external_links`.

- [ ] **Step 3: Implement the boundary and engine**

In `apps/core/services/parser.py`: add the `external_links` field to `ParsedWikitext`, the `ParsedMarkdown` dataclass, the protocol method, the two contract constants, and `parse_markdown_facts(markdown)` that dispatches like `parse_wikitext` (raising `ParserNotConfigured` when unregistered).

In `apps/parser/engine.py`:
- Wikitext external links: linear scan for `[` followed by `http://`/`https://`, stop at whitespace or `]`, skip `[[`; deduplicate in document order.
- `parse_markdown`: wikilinks via the existing `[[target|label]]` scan; transclusions via the existing template-target scan; external links by walking `markdown_it.MarkdownIt("commonmark", {"html": False, "linkify": False})` token stream and collecting `link_open` `href` values whose scheme is `http`/`https`. Image destinations are not `link_open` tokens, so they are naturally excluded. Deduplicate in document order.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest apps/parser/tests.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/core/services/parser.py apps/parser/engine.py apps/parser/tests.py
git commit -m "feat(parser): add markdown facts and external links"
```

---

### Task 2: Contracts, internal endpoint and Rust parity

**Files:**
- Modify: `apps/parser/conformance.py`, `apps/parser/remote.py`, `apps/api/views/internal.py`, `apps/api/internal_urls.py`, `apps/api/tests/test_internal_api.py`
- Create: `apps/parser/contracts/parse-markdown-v1.json`, `docs/contracts/parse-markdown-v1.md`
- Modify: `apps/parser/contracts/parse-v1.json`, `docs/contracts/parse-v1.md`
- Modify: `services/parser/src/parser.rs`, `services/parser/src/markdown.rs`, `services/parser/src/main.rs`
- Modify: `services/parser/tests/conformance.rs`, `services/parser/tests/markdown_conformance.rs`
- Modify: `docs/apps/parser/index.md`

**Interfaces:**
- Consumes: Task 1's dataclasses and constants.
- Produces:
  - `check_markdown_conformance(parser, cases=None) -> list[str]`
  - `POST /internal/v1/parse-markdown` with header `X-Djanki-Contract: markdown-parser/1`
  - `RemoteWikitextParser.parse_markdown`

- [ ] **Step 1: Extend fixtures and conformance tests**

Add `"external_links": []` to every case in `parse-v1.json` and one case with `"See [https://example.com x]"` → `["https://example.com"]`. Create `parse-markdown-v1.json` with at least: plain text, wikilink + transclusion + inline link, autolink, image/relative/mailto exclusions, and CJK text. Extend `conformance.py` with `ParsedMarkdown`, `load_markdown_cases`, and `check_markdown_conformance`; compare all three fields.

Add an endpoint test in `apps/api/tests/test_internal_api.py` asserting that a token-authenticated POST to `/internal/v1/parse-markdown` with `[[Foo]] {{Bar}} [x](https://e.com)` returns 200, `link_targets == ["Foo"]`, `template_targets == ["Bar"]`, `external_links == ["https://e.com"]`, and the `markdown-parser/1` contract header; and that the route 404s when the token is unset.

- [ ] **Step 2: Run conformance tests to verify they fail**

Run: `uv run pytest apps/parser/tests.py -k conformance -q`
Expected: FAIL because the engine lacks the new fixture check/fields.

- [ ] **Step 3: Implement the contract surfaces**

- `apps/parser/remote.py`: add `parse_markdown` posting `{"markdown": text}` to `/internal/v1/parse-markdown`, verifying the `markdown-parser/1` header, returning `ParsedMarkdown`.
- `apps/api/views/internal.py`: add `InternalParseMarkdownRequestSerializer` (`markdown`, max 1,000,000) and `InternalParseMarkdownView` mirroring the parse view; include `template_targets`, `link_targets`, `external_links`.
- `apps/api/internal_urls.py`: route `parse-markdown`.
- Rust `parser.rs`: add `external_links: Vec<String>`; extract absolute http(s) `[url label]` links with a linear scan.
- Rust `markdown.rs`: add `pub struct ParsedMarkdown { link_targets, template_targets, external_links }` and `pub fn parse_markdown(text: &str) -> ParsedMarkdown`; use `pulldown_cmark` `Event::Start(Tag::Link { dest_url, .. })` for absolute http(s), and share the wikilink/template scans with `parser.rs` (make them `pub(crate)`).
- Rust `main.rs`: include `external_links` in the parse response; add `POST /internal/v1/parse-markdown` returning `markdown-parser/1`.
- Update both contract docs and `docs/apps/parser/index.md`.

- [ ] **Step 4: Run tests and Rust checks**

Run: `uv run pytest apps/parser/tests.py apps/api/tests/test_internal_api.py -q`
Run: `cargo test --manifest-path services/parser/Cargo.toml`
Run: `cargo clippy --manifest-path services/parser/Cargo.toml -- -D warnings`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/parser apps/api docs/contracts docs/apps/parser services/parser
git commit -m "feat(parser): add markdown-facts contract and external links"
```

---

### Task 3: Link projections, sync and rebuild service

**Files:**
- Create: `apps/core/models/link_binding.py`, `apps/core/services/links.py`, `apps/core/migrations/0008_linkbinding_externallinkbinding.py`
- Modify: `apps/core/models/__init__.py`, `apps/core/apps.py`
- Test: `apps/core/tests/test_link_bindings.py`

**Interfaces:**
- Consumes: `get_revision_state`, `normalize_title`, `parse_wikitext`, `parse_markdown_facts`.
- Produces:
  - `LinkBinding` and `ExternalLinkBinding` models (fields per spec).
  - `sync_link_bindings(*, page, revision, properties) -> None` (registered as `"link_bindings"`).
  - `rebuild_link_bindings(*, check_only: bool = False) -> LinkRebuildReport` with fields `pages_scanned`, `released`, `created`, `drift`.

- [ ] **Step 1: Write failing model/sync tests**

```python
def test_wikitext_revision_records_links_and_transclusions(user):
    page = make_page(title="Source", main="See [[Target]] and {{Tpl}}.", author=user)
    rows = set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True)
        .values_list("kind", "namespace", "normalized_title")
    )
    assert rows == {("link", 0, "target"), ("transclusion", 10, "tpl")}


def test_link_targets_are_canonicalized(user):
    page = make_page(
        title="Canon", main="[[Foo#Bar]] [[:Category:Cat]] [[Image:Pic.png]]", author=user
    )
    rows = set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True)
        .values_list("kind", "namespace", "normalized_title")
    )
    assert rows == {("link", 0, "foo"), ("link", 14, "cat"), ("link", 6, "pic.png")}


def test_markdown_revision_records_links_and_external_links(user):
    page = make_page(
        title="Md",
        main="[[Foo]] {{Bar}} [site](https://example.com) ![i](https://img.example/x.png)",
        author=user,
        content_model="markdown",
    )
    assert set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True)
        .values_list("kind", "normalized_title")
    ) == {("link", "foo"), ("transclusion", "bar")}
    assert list(
        ExternalLinkBinding.objects.filter(source_page=page, released_at__isnull=True)
        .values_list("url", flat=True)
    ) == ["https://example.com"]


def test_new_revision_releases_removed_links(user):
    page = make_page(title="Edit Me", main="[[Old]]", author=user)
    make_revision(page, main="[[New]]")
    active = set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True)
        .values_list("normalized_title", flat=True)
    )
    assert active == {"new"}


def test_rebuild_check_reports_drift(user):
    page = make_page(title="Drift", main="[[Gone]]", author=user)
    LinkBinding.objects.filter(source_page=page).delete()
    assert rebuild_link_bindings(check_only=True).drift == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/core/tests/test_link_bindings.py -q`
Expected: FAIL with `ImportError` for the models/services.

- [ ] **Step 3: Implement models, migration, sync and rebuild**

Create the models exactly as the spec's tables: `LinkBinding` with `kind` (`link`/`transclusion` check constraint), unique active `(source_page, kind, namespace, normalized_title)`, indexes per spec; `ExternalLinkBinding` with unique active `(source_page, url)`.

In `apps/core/services/links.py`:
- `_canonical_target(raw, *, default_namespace)` implements the four
  canonicalization rules from the spec. Links pass `MAIN`; transclusions pass
  `TEMPLATE`; a leading `:` forces `MAIN` after the colon is removed.
- `_desired_references(revision)` reads `SlotRole.MAIN`, dispatches on `content_model` (`wikitext` → `parse_wikitext`; `markdown` → `parse_markdown_facts`; other models → no references), returns `link_rows` keyed by `(kind, namespace, key)` and `urls`.
- `sync_link_bindings` releases removed active rows (`released_at`, `released_revision`), creates missing rows; no deletes.
- `rebuild_link_bindings` scans `Page.objects.exclude(current_revision__isnull=True)`, computes desired/actual sets, returns `drift` in check mode without writing; otherwise replaces rows atomically and returns counts.
- Register the sync in `CoreConfig.ready()`.

Generate the migration:

```bash
uv run python manage.py makemigrations core -n linkbinding_externallinkbinding
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest apps/core/tests/test_link_bindings.py -q`
Run: `uv run mypy apps config`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/core/models apps/core/services/links.py apps/core/apps.py apps/core/migrations apps/core/tests/test_link_bindings.py
git commit -m "feat(core): add link and external-link projections"
```

---

### Task 4: Projection release, restore and rebuild command

**Files:**
- Modify: `apps/core/services/pages.py` (`_release_active_projections`)
- Create: `apps/core/management/commands/rebuild_link_bindings.py`
- Test: `apps/core/tests/test_link_bindings.py`
- Modify: `docs/apps/core/index.md`

**Interfaces:**
- Consumes: Task 3's models and `rebuild_link_bindings`.
- Produces: release on delete, resync on restore, `uv run python manage.py rebuild_link_bindings [--check]`.

- [ ] **Step 1: Write failing lifecycle/command tests**

```python
def test_delete_releases_links_and_restore_recreates_them(user):
    page = make_page(title="Lifecycle", main="[[Kept]]", author=user)
    delete_page(page_id=page.pk, author=user, base_revid=page.current_revision_id)
    assert not LinkBinding.objects.filter(source_page=page, released_at__isnull=True).exists()
    page.refresh_from_db()
    restore_page(page_id=page.pk, author=user, base_revid=page.current_revision_id)
    assert LinkBinding.objects.filter(source_page=page, released_at__isnull=True).exists()


def test_rebuild_command_check_reports_drift(user, capsys):
    page = make_page(title="Command", main="[[One]]", author=user)
    LinkBinding.objects.filter(source_page=page).delete()
    call_command("rebuild_link_bindings", "--check")
    assert "drift=1" in capsys.readouterr().out
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/core/tests/test_link_bindings.py -k "releases or restore or command" -q`
Expected: FAIL (links stay active; command missing).

- [ ] **Step 3: Implement release and the command**

Add `page.link_bindings.filter(released_at__isnull=True).update(...)` and the same for `external_link_bindings` in `_release_active_projections`. Create the command as a thin wrapper printing `pages=… released=… created=… drift=…`, with `--check`. Document the projection, the command and delete/restore behavior in `docs/apps/core/index.md`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest apps/core/tests/test_link_bindings.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/core/services/pages.py apps/core/management/commands/rebuild_link_bindings.py apps/core/tests/test_link_bindings.py docs/apps/core/index.md
git commit -m "feat(core): release links on delete and add rebuild command"
```

---

### Task 5: Keep `Page.redirect_target` in sync on edit

**Files:**
- Modify: `apps/core/services/pages.py`
- Test: `apps/core/tests/test_redirect_state.py`

**Interfaces:**
- Consumes: `properties.redirect.target_page_id`, existing `create_page`/`edit_page`.
- Produces: `_apply_redirect_target(page: Page, properties: dict) -> None`; `create_page` and `edit_page` both call it inside the transaction.

- [ ] **Step 1: Write failing tests**

```python
def test_edit_page_adds_retargets_and_removes_redirect(user):
    target = make_page(title="Dest", author=user)
    other = make_page(title="Other", author=user)
    page = make_page(title="Src", author=user)
    props = default_properties("Src")
    props["redirect"] = {"target_page_id": target.pk}
    edit_page(page_id=page.pk, author=user, base_revid=page.current_revision_id, properties=props)
    page.refresh_from_db()
    assert page.redirect_target_id == target.pk
    props["redirect"] = {"target_page_id": other.pk}
    edit_page(page_id=page.pk, author=user, base_revid=page.current_revision_id, properties=props)
    page.refresh_from_db()
    assert page.redirect_target_id == other.pk
    props["redirect"] = None
    edit_page(page_id=page.pk, author=user, base_revid=page.current_revision_id, properties=props)
    page.refresh_from_db()
    assert page.redirect_target_id is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/core/tests/test_redirect_state.py -q`
Expected: FAIL after the first edit (FK stays `None`).

- [ ] **Step 3: Extract and call the helper**

Move the `properties.get("redirect")` block from `create_page` into `_apply_redirect_target(page, properties)` (same validation and `page.save(update_fields=["redirect_target", "updated_at"])`). Call it in `create_page` after `create_revision`; in `edit_page`, call it after `create_revision` with the effective properties (`properties` when supplied, otherwise `current_properties.as_json()`).

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/core/tests/test_redirect_state.py apps/core/tests/test_pages.py apps/core/tests/test_moves.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/core/services/pages.py apps/core/tests/test_redirect_state.py
git commit -m "fix(core): keep redirect target in sync on edits"
```

---

### Task 6: Listing framework

**Files:**
- Create: `apps/special/services/listings.py`, `apps/special/services/cells.py`
- Modify: `apps/special/services/__init__.py`, `docs/apps/special/index.md`
- Test: `apps/special/tests.py`

**Interfaces:**
- Produces:
  - `Column(key: str, label: str, kind: str)`
  - `Param(name: str, label: str, max_length: int = 255)`
  - `Listing(slug, title, description, section, columns, source, row, params=(), supports_pagination=True)`
  - `LISTINGS: dict[str, Listing]`, `get_listing(slug, registry=None)`,
    `listing_sections(registry=None)`
  - `resolve_params(listing, query_params) -> dict[str, str]`
  - cell helpers: `text_cell`, `number_cell`, `datetime_cell`, `page_cell(page)`, `title_cell(namespace, display_title)`, `revision_cell(revid)`, `url_cell(text, url)`
  - `full_title(namespace: int, title: str) -> str`

- [ ] **Step 1: Write failing framework tests**

```python
def _sample_listing():
    return Listing(
        slug="sample",
        title="Sample",
        description="Sample listing",
        section="pages",
        columns=(Column("title", "Title", "text"),),
        source=lambda request, params: [],
        row=lambda obj: [text_cell(str(obj))],
        params=(Param("prefix", "Prefix"),),
    )


def test_listing_registry_lookup_and_sections():
    listing = _sample_listing()
    registry = {"sample": listing}
    assert get_listing("sample", registry) is listing
    assert get_listing("missing", registry) is None
    assert [section for section, _ in listing_sections(registry)] == ["pages"]


def test_resolve_params_ignores_unknown_and_truncates():
    listing = _sample_listing()
    params = resolve_params(listing, {"prefix": "A" * 500, "unknown": "x"})
    assert params["prefix"] == "A" * 255


def test_cells_render_page_and_title_links():
    page = make_page(title="Cell Page")
    cell = page_cell(page)
    assert cell["url"] == "/wiki/Cell_Page"
    assert title_cell(14, "Cat")["url"] == "/wiki/Category:Cat"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "registry or resolve_params or cells" -q`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement the framework**

`cells.py` builds `{"text", "url"}` dicts; `full_title` returns `Namespace:Title` via `namespace_name` with spaces preserved (URL building uses the title as-is; Django routes accept spaces). `listings.py` defines the dataclasses, an empty `LISTINGS = {}` registry, `get_listing`, `listing_sections` (ordered: maintenance, pages, files, links, users, system), and `resolve_params` (missing/unknown → `""`, values trimmed and truncated to `max_length`). The catalogue imports arrive in Tasks 7–13.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/special/tests.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special/services/listings.py apps/special/services/cells.py apps/special/services/__init__.py apps/special/tests.py
git commit -m "feat(special): add declarative listing framework"
```

---

### Task 7: Routes, generic view, templates and index

**Files:**
- Create: `apps/webui/views/special.py`
- Create: `apps/webui/templates/webui/special/base.html`, `index.html`, `list.html`, `action.html`, `page_info.html`, `category_tree.html`, `statistics.html`, `version.html`, `namespaces.html`
- Create: `apps/special/services/catalog/__init__.py`, `apps/special/services/catalog/pages.py`
- Modify: `apps/special/services/listings.py`, `apps/webui/urls.py`
- Test: `apps/webui/tests.py`
- Modify: `docs/routes/index.md`

**Interfaces:**
- Consumes: `get_listing`, `listing_sections`, `resolve_params`.
- Produces: `LISTINGS["new-pages"]` and routes `/special/`, `/special/maintenance/`, `POST /special/maintenance/<slug>/`, `/special/random/`, `/special/<slug>/`.

- [ ] **Step 1: Write failing route tests**

```python
def test_special_index_and_listing_render(user):
    create_page(title="Visible", main="[[Gone]]", author=user)
    client = Client()
    client.force_login(user)
    assert client.get("/special/").status_code == 200
    response = client.get("/special/new-pages/")
    assert response.status_code == 200
    assert b"Visible" in response.content


def test_special_listing_requires_read(plain_user):
    client = Client()
    client.force_login(plain_user)
    assert client.get("/special/new-pages/").status_code == 403


def test_unknown_listing_is_404(user):
    client = Client()
    client.force_login(user)
    assert client.get("/special/nope/").status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/webui/tests.py -k special -q`
Expected: FAIL with 404 for `/special/`.

- [ ] **Step 3: Implement views, routes and templates**

Add the `new-pages` listing to `apps/special/services/catalog/pages.py` (live `Page` rows, newest `created_at`, page-title cell) and import the catalogue into `LISTINGS` so the generic route has a real entry.

`special_index_view` lists sections and bespoke pages; `special_listing_view` checks `can(user, "read")` → `HttpResponseForbidden`, resolves params, paginates 50 (QuerySet or Sequence), and builds rows as `list[cell]`. `special_random_view` picks a random visible page and redirects. `special_action_view` lands in Task 9; create the route and a placeholder view returning 405 now so URL ordering is fixed. Templates extend `special/base.html`; `list.html` renders columns and cells, keeps query params in pagination links, and shows `empty_message`. Update `docs/routes/index.md`.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/webui/tests.py -k special -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/webui/views/special.py apps/webui/templates/webui/special apps/webui/urls.py apps/webui/tests.py docs/routes/index.md
git commit -m "feat(webui): add special page routes and listing view"
```

---

### Task 8: Phase 1 listings

**Files:**
- Create: `apps/special/services/catalog/__init__.py`, `apps/special/services/catalog/pages.py`
- Modify: `apps/special/services/listings.py`
- Test: `apps/special/tests.py`
- Modify: `docs/apps/special/index.md`

**Interfaces:**
- Consumes: framework, `LinkBinding`, `Page.redirect_target`, `TitleBinding`, `Block`.
- Produces `LISTINGS["broken-redirects"]`, `["lonely-pages"]`, `["blocks"]` (sources in the spec).

- [ ] **Step 1: Write failing data tests**

```python
def test_broken_redirects_lists_only_broken_targets(user):
    target = make_page(title="Target", author=user)
    other = make_page(title="Other", author=user)
    good = make_page(title="Good", author=user)
    props = default_properties("Good")
    props["redirect"] = {"target_page_id": other.pk}
    edit_page(page_id=good.pk, author=user, base_revid=good.current_revision_id, properties=props)
    bad = make_page(title="Bad", author=user)
    props = default_properties("Bad")
    props["redirect"] = {"target_page_id": target.pk}
    edit_page(page_id=bad.pk, author=user, base_revid=bad.current_revision_id, properties=props)
    delete_page(page_id=target.pk, author=user, base_revid=target.current_revision_id)
    client = Client(); client.force_login(user)
    body = client.get("/special/broken-redirects/").content.decode()
    assert "Bad" in body and "Good" not in body


def test_lonely_pages_excludes_linked_targets(user):
    linked = make_page(title="Linked", author=user)
    make_page(title="Lonely", author=user)
    make_page(title="Linker", main="[[Linked]]", author=user)
    client = Client(); client.force_login(user)
    body = client.get("/special/lonely-pages/").content.decode()
    assert "Lonely" in body and "Linked" not in body


def test_blocks_list_shows_active_only(user):
    blocked = make_user(username="banned-user")
    block_user(target=blocked, blocked_by=user)
    client = Client(); client.force_login(user)
    assert "banned-user" in client.get("/special/blocks/").content.decode()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "broken_redirects or lonely_pages or blocks_list" -q`
Expected: FAIL with 404 for the slugs.

- [ ] **Step 3: Implement the four listings**

- `broken-redirects`: live redirects where `redirect_target__is_deleted=True`, self-redirect, or no active primary `TitleBinding` for the target (use `Exists` with `OuterRef("redirect_target")`).
- `lonely-pages`: live, non-redirect main-namespace pages whose active primary key has no active `kind=link` inbound `LinkBinding` from a live source page; annotate the page key with a `Subquery` and use `Exists`; exclude self-links by comparing source page ids where practical.
- `blocks`: active rows (`start_at <= now`, `unblocked_at IS NULL`, `is_deleted=False`, and `expires_at IS NULL OR expires_at > now`), with `target=user|ip|range` and `autoblock=1` filters; columns target, reason, issuer, start, expiry.

Document the four pages in `docs/apps/special/index.md`.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/special/tests.py apps/webui/tests.py -k "special or broken_redirects or lonely or blocks" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special/services/catalog apps/special/services/listings.py apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add maintenance listings"
```

---

### Task 9: Maintenance actions and GC service refactor

**Files:**
- Create: `apps/special/services/maintenance.py`, `apps/core/services/gc.py`
- Modify: `apps/core/management/commands/gc_content.py`, `apps/webui/views/special.py`, `apps/webui/templates/webui/special/action.html`, `apps/special/services/operations.py`
- Test: `apps/special/tests.py`, `apps/core/tests/test_gc.py`
- Modify: `docs/apps/special/index.md`

**Interfaces:**
- Produces:
  - `GcReport(orphaned: int, bytes_reclaimed: int, deleted: int)` and `gc_unreferenced_content(*, check_only=False, batch_size=500) -> GcReport`
  - `MaintenanceAction(slug, label, description, supports_check, requires_confirm, run)`
  - `MAINTENANCE_ACTIONS: dict[str, MaintenanceAction]`
  - `POST /special/maintenance/<slug>/` with `mode=check|run` and `confirm=yes` for GC runs.

- [ ] **Step 1: Write failing action tests**

```python
def test_action_requires_import_permission(plain_user):
    client = Client(); client.force_login(plain_user)
    assert client.post("/special/maintenance/rebuild-link-bindings/").status_code == 403


def test_action_rejects_get(user):
    client = Client(); client.force_login(user)
    assert client.get("/special/maintenance/rebuild-link-bindings/").status_code == 405


def test_action_runs_and_audits_once(user):
    client = Client(); client.force_login(user)
    response = client.post("/special/maintenance/rebuild-link-bindings/", {"mode": "run"})
    assert response.status_code == 200
    assert OperationLog.objects.filter(event="maintenance.link_bindings").count() == 1


def test_gc_run_requires_confirmation(user):
    client = Client(); client.force_login(user)
    response = client.post("/special/maintenance/gc-content/", {"mode": "run"})
    assert response.status_code == 400
    assert "confirm" in response.content.decode()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "action or gc_run" -q`
Expected: FAIL (placeholder view returns 405 for POST; service missing).

- [ ] **Step 3: Implement GC service, action registry and view**

Move the scan/delete loop from `gc_content.py` into `apps/core/services/gc.py`; the command prints the same message shape and calls the service. Build `MAINTENANCE_ACTIONS` for the six actions from the spec, each calling its existing rebuild service with `check_only=mode == "check"`, or `gc_unreferenced_content`. Normalize each result into a `dict[str, int | str]`: title/category/file/link return report dataclasses (`__dict__`), `rebuild_template_bindings` returns an `int` (record it as `previous`). The action view: require `can(user, "import")`, require POST, parse `mode`, enforce `confirm` for GC run, call the action, render the report, and on `run` call `record_operation` once with the short event name and report counts. `record_operation` gains no schema change. Update the action template to show check/run forms and CSRF tokens.

- [ ] **Step 4: Run tests and lint**

Run: `uv run pytest apps/special/tests.py apps/core/tests/test_gc.py -q`
Run: `uv run pytest apps/webui/tests.py -k special -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special/services apps/core/services/gc.py apps/core/management/commands/gc_content.py apps/webui/views/special.py apps/webui/templates/webui/special/action.html apps/special/tests.py apps/core/tests/test_gc.py docs/apps/special/index.md
git commit -m "feat(special): add permission-gated maintenance actions"
```

---

### Task 10: Phase 2 page listings

**Files:**
- Modify: `apps/special/services/catalog/pages.py`, `apps/special/services/listings.py`
- Test: `apps/special/tests.py`
- Modify: `docs/apps/special/index.md`

**Interfaces:**
- Produces listings: `all-pages`, `redirects`, `double-redirects`, `protected-pages`, `protected-titles`, `short-pages`, `long-pages`, `most-revisions`, `most-categories`, `uncategorized-pages`, `categories`, `category-tree` (bespoke), `page-info` (bespoke).

- [ ] **Step 1: Write failing tests**

Cover: `all-pages` prefix filter, `double-redirects` only chains, `protected-pages` active level, `short-pages` order by `Content.size`, `uncategorized-pages` excludes categorized pages, `page-info` shows protection/categories, `category-tree` nests a child category under its parent. Use `make_page`, `protect_page`, and category properties.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "all_pages or double_redirects or protected or short_pages or uncategorized or page_info or category_tree" -q`
Expected: FAIL with 404.

- [ ] **Step 3: Implement the listings**

Use annotate/Subquery for size and counts; follow the spec's sources. `category-tree` and `page-info` render through their bespoke templates from Task 7 (add the two views to `apps/webui/views/special.py` and register their routes before the generic `/special/<slug>/` route). Keep all queries `select_related`/`prefetch_related` clean.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/special/tests.py -k "page or redirect or protected or category" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special apps/webui/views/special.py apps/webui/urls.py apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add page and category reports"
```

---

### Task 11: Phase 2 file and template listings

**Files:**
- Create: `apps/special/services/catalog/files.py`
- Modify: `apps/special/services/listings.py`
- Test: `apps/special/tests.py`
- Modify: `docs/apps/special/index.md`

**Interfaces:**
- Produces listings: `files`, `new-files`, `unused-files`, `duplicate-files`, `media-statistics`, `mime-search`, `most-linked-files`, `unused-templates`, `most-transclusions`, `unused-categories`.

- [ ] **Step 1: Write failing tests**

Create files with `File.objects.create(title=…, storage_key=…, original_name=…, sha1=…, mime_type=…)`, link one via a page containing `[[File:Used.png]]` (the revision transaction syncs `FileUsageBinding`), then assert:

```python
def test_unused_files_excludes_used_file(user):
    File.objects.create(title="Used.png", storage_key="used", original_name="Used.png", sha1="a" * 40)
    File.objects.create(
        title="Unused.png", storage_key="unused", original_name="Unused.png", sha1="b" * 40
    )
    make_page(title="Uses", main="[[File:Used.png]]", author=user)
    client = Client(); client.force_login(user)
    body = client.get("/special/unused-files/").content.decode()
    assert "Unused.png" in body and "Used.png" not in body


def test_duplicate_files_groups_equal_sha1(user):
    File.objects.create(title="A.png", storage_key="a", original_name="A.png", sha1="x" * 40)
    File.objects.create(title="B.png", storage_key="b", original_name="B.png", sha1="x" * 40)
    client = Client(); client.force_login(user)
    body = client.get("/special/duplicate-files/").content.decode()
    assert "A.png" in body and "B.png" in body
```

Also assert: `media-statistics` aggregates MIME counts/bytes; `unused-templates` excludes a transcluded `Template:Box`; `unused-categories` excludes a category with an active member.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "files or templates or categories" -q`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

File comparisons use Python-side normalized title keys per the spec (small sets); grouped reports return `Sequence`; MIME search validates and trims the `mime` param. `most-linked-files` groups active `FileUsageBinding` keys and maps to active files.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/special/tests.py -k "files or templates or categories" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add file and template reports"
```

---

### Task 12: Phase 2 user, admin and system pages

**Files:**
- Create: `apps/special/services/catalog/users.py`, `apps/special/services/catalog/system.py`
- Modify: `apps/special/services/listings.py`, `apps/webui/views/special.py`, `apps/webui/urls.py`
- Test: `apps/special/tests.py`
- Modify: `docs/apps/special/index.md`

**Interfaces:**
- Produces listings: `active-users`, `user-contributions`, `users`, `groups`, `log`; bespoke `statistics`, `version`, `namespaces`, plus `random` (already routed).

- [ ] **Step 1: Write failing tests**

Assert `active-users` includes a recent editor and excludes an inactive account; `user-contributions?user=<name>` lists that user's revisions; `groups` shows permission counts; `statistics`/`version`/`namespaces` return 200; `/special/random/` redirects to a page URL.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "active_users or contributions or groups or statistics or version or namespaces or random" -q`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

Use `Revision` aggregates for active users and contributions, `Group`/`Permission` for groups, `OperationLog` for the log listing, and simple counts for statistics; version reads `django.get_version()` and `platform.python_version()`; namespaces uses `namespaces_info()`; random chooses from `visible_pages` by count/offset rather than `order_by("?")` on SQLite.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/special/tests.py -k "users or groups or statistics or version or namespaces or random" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special apps/webui/views/special.py apps/webui/urls.py apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add user and system reports"
```

---

### Task 13: Phase 3 link-dependent listings

**Files:**
- Create: `apps/special/services/catalog/links.py`
- Modify: `apps/special/services/listings.py`
- Test: `apps/special/tests.py`
- Modify: `docs/apps/special/index.md`

**Interfaces:**
- Produces listings: `wanted-pages`, `wanted-categories`, `wanted-files`, `wanted-templates`, `what-links-here`, `most-linked-pages`, `related-changes`, `external-link-search`, `lonely-talk-pages`.

- [ ] **Step 1: Write failing tests**

- Wanted pages: `[[Missing]]` from two pages appears with count 2; creating the page removes it.
- Wanted categories/files/templates: unresolved `properties.categories`, `[[File:…]]`, and `{{Tpl}}` appear; resolving removes them.
- `what-links-here?title=Target` lists the linking page.
- `most-linked-pages` orders by inbound count.
- `related-changes?title=Hub` includes a revision to a page linked from Hub.
- `external-link-search?q=example` finds the URL.
- `lonely-talk-pages` lists an unlinked `Talk:Foo` page.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/special/tests.py -k "wanted or links_here or most_linked or related or external" -q`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

Join `LinkBinding` against active `TitleBinding` for resolution; group wanted rows with `Count`; `what-links-here` normalizes the supplied title and filters live source pages; `related-changes` loads outgoing links, resolves targets, and fetches revisions since `now - 30 days`; external search filters active `ExternalLinkBinding.url__icontains=q`.

- [ ] **Step 4: Run tests**

Run: `uv run pytest apps/special/tests.py -k "wanted or links or linked or related or external" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/special apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add link-graph reports"
```

---

### Task 14: Documentation, ADR and full verification

**Files:**
- Create: `docs/arch/decisions/0016-link-graph-projections.md`
- Modify: `docs/arch/decisions/index.md`, `docs/apps/special/index.md`, `docs/apps/core/index.md`, `docs/apps/parser/index.md`, `docs/routes/index.md`, `docs/todo.md`, `docs/arch/apps.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Write the ADR and doc sweep**

ADR 0016 records: link graph as a rebuildable projection; resolution by `(namespace, normalized_title)` against active `TitleBinding`; external links as a sibling projection; canonicalization at sync time; redirect-state synchronization as a precondition. Remove the implemented special-page follow-ups from `docs/todo.md`, keep soft IP blocks/protection notifications/paragraph-editor UI, add file categories and global/central pages to non-goals. Update CLAUDE.md's app map, projection list, command list and gotchas.

- [ ] **Step 2: Run the full verification suite**

```bash
uv run ruff check .
uv run black --check .
uv run mypy apps config
uv run pytest -q --cov=apps --cov=common --cov-report=term-missing --cov-fail-under=85
cargo test --manifest-path services/parser/Cargo.toml
cargo clippy --manifest-path services/parser/Cargo.toml -- -D warnings
rm -f /tmp/djanki-fresh.sqlite3
DJANGO_DB_PATH=/tmp/djanki-fresh.sqlite3 uv run python manage.py migrate --noinput
DJANGO_DB_PATH=/tmp/djanki-fresh.sqlite3 uv run python manage.py shell -c \
  "from django.contrib.auth.models import Group; print({g.name: g.permissions.count() for g in Group.objects.all()})"
```

Expected: lint/type/tests green at or above 85%; Rust green; fresh-DB group counts unchanged (`user:3, autoconfirmed:5, sysop:9, interface-admin:3, bot:3, suppress:2, bureaucrat:2`).

- [ ] **Step 3: Commit and push**

```bash
git add docs CLAUDE.md
git commit -m "docs: record special pages, link projections and ADR 0016"
git push
```

---

## Self-Review Notes

- Spec coverage: parser facts (Tasks 1–2), projections and canonicalization (3–4), redirect fix (5), framework/routes (6–7), all catalogue entries (8–13), docs/ADR (14).
- Type consistency: `rebuild_link_bindings` returns `LinkRebuildReport` everywhere; `parse_markdown_facts` and `parse_markdown` names match; listing source returns `QuerySet | Sequence`.
- The five Review Focus items map to tests in Tasks 1, 3, 5, 7/8, and 9.
