# 特殊页面与链接图实现计划

> **致智能体执行者：** 必需的子技能（REQUIRED SUB-SKILL）：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现本计划。使用复选框（`- [ ]`）语法进行跟踪。

**目标：** 构建 `/special/` 页面套件、为其提供数据的可重建链接/外部链接投影、Markdown 链接事实，以及权限门控的维护操作。

**架构：** 用 Markdown 事实和 wikitext 外部链接扩展解析器边界；在现有的修订事务中写入两张投影表；通过一个通用视图加五个定制页面渲染约 40 个声明式列表；在 `core.import_data` 之后以进程内方式运行维护命令。

**技术栈：** Django 6、DRF、markdown-it-py、Rust 解析器服务（零外部依赖）、pytest、mypy、ruff/black。

**规格：** `docs/superpowers/specs/2026-12-05-special-pages-design.md`

## 全局约束

- Python >= 3.12，Django >= 6.0.3；行宽 100；`ruff check .`、`black .`、`mypy apps config`、`uv run pytest`，覆盖率 85%。
- 每个函数都有 docstring；任何代码改动都在同一任务中记录到 `docs/` 下。
- 所有写入都在 `transaction.atomic()` 内通过服务完成；列表是只读的。
- 投影行永不删除；`released_at IS NULL` 表示活跃。
- SQLite 与 PostgreSQL 行为必须一致；不在 SQL 侧做标题规范化。
- `base_revid` 与 `WriteResult` 约定保持不变。
- 解析器与搜索保持在版本化契约之后；允许新增字段，不允许改变类型。

## 审查重点

- 包含 `[[...]]`、`{{...}}` 和 `[text](https://…)` 的 Markdown 页面——尽管事实解析器最初是只为 wikitext 编写的，这些也必须被捕获。
- 带有 `#fragment`、前导 `:` 或 `Image:` 别名的链接目标——处理错误会静默清空 wanted/broken 报告。
- 通过编辑 `properties.redirect` 添加、改指向或移除的重定向——列表必须跟随 FK。
- 已删除/已隐藏的页面和修订不得通过任何列表或链接报告泄露。
- 维护操作必须拒绝 GET、非 `core.import_data` 调用者，以及未经确认的 GC，并且每次运行恰好记录一条审计行。

---

### 任务 1：Python 中的解析器事实

**文件：**
- 修改：`apps/core/services/parser.py`
- 修改：`apps/parser/engine.py`
- 测试：`apps/parser/tests.py`

**接口：**
- 消费：`ParsedWikitext`、`register_wikitext_parser`、`normalize_title` 约定。
- 产出：
  - `ParsedWikitext.external_links: list[str]`
  - `ParsedMarkdown(link_targets: list[str], template_targets: list[str], external_links: list[str])`
  - `WikitextParser.parse_markdown(self, markdown: str) -> ParsedMarkdown`
  - `parse_markdown_facts(markdown: str) -> ParsedMarkdown`
  - `MARKDOWN_PARSE_CONTRACT_NAME = "markdown-parser"`, `MARKDOWN_PARSE_CONTRACT_VERSION = 1`

- [ ] **步骤 1：在 `apps/parser/tests.py` 中编写会失败的测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/parser/tests.py -k "external_links or markdown_facts" -q`
预期：因 `parse_markdown_facts` 和 `external_links` 出现 `AttributeError` / `ImportError` 而失败。

- [ ] **步骤 3：实现边界与引擎**

在 `apps/core/services/parser.py` 中：为 `ParsedWikitext` 添加 `external_links` 字段、`ParsedMarkdown` 数据类、协议方法、两个契约常量，以及像 `parse_wikitext` 一样分派的 `parse_markdown_facts(markdown)`（未注册时抛出 `ParserNotConfigured`）。

在 `apps/parser/engine.py` 中：
- Wikitext 外部链接：线性扫描 `[` 后跟 `http://`/`https://`，在空白或 `]` 处停止，跳过 `[[`；按文档顺序去重。
- `parse_markdown`：wikilinks 通过现有的 `[[target|label]]` 扫描；transclusions 通过现有的 template-target 扫描；外部链接通过遍历 `markdown_it.MarkdownIt("commonmark", {"html": False, "linkify": False})` token 流并收集 scheme 为 `http`/`https` 的 `link_open` `href` 值。图片目标不是 `link_open` token，因此自然被排除。按文档顺序去重。

- [ ] **步骤 4：运行测试以确认它们通过**

运行：`uv run pytest apps/parser/tests.py -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/core/services/parser.py apps/parser/engine.py apps/parser/tests.py
git commit -m "feat(parser): add markdown facts and external links"
```

---

### 任务 2：契约、内部端点与 Rust 一致性

**文件：**
- 修改：`apps/parser/conformance.py`、`apps/parser/remote.py`、`apps/api/views/internal.py`、`apps/api/internal_urls.py`、`apps/api/tests/test_internal_api.py`
- 创建：`apps/parser/contracts/parse-markdown-v1.json`、`docs/contracts/parse-markdown-v1.md`
- 修改：`apps/parser/contracts/parse-v1.json`、`docs/contracts/parse-v1.md`
- 修改：`services/parser/src/parser.rs`、`services/parser/src/markdown.rs`、`services/parser/src/main.rs`
- 修改：`services/parser/tests/conformance.rs`、`services/parser/tests/markdown_conformance.rs`
- 修改：`docs/apps/parser/index.md`

**接口：**
- 消费：任务 1 的数据类和常量。
- 产出：
  - `check_markdown_conformance(parser, cases=None) -> list[str]`
  - `POST /internal/v1/parse-markdown` 带请求头 `X-Djanki-Contract: markdown-parser/1`
  - `RemoteWikitextParser.parse_markdown`

- [ ] **步骤 1：扩展测试夹具与一致性测试**

为 `parse-v1.json` 中的每个用例添加 `"external_links": []`，并添加一个 `"See [https://example.com x]"` → `["https://example.com"]` 的用例。创建 `parse-markdown-v1.json`，至少包含：纯文本、wikilink + transclusion + 行内链接、autolink、图片/相对链接/mailto 排除项，以及 CJK 文本。用 `ParsedMarkdown`、`load_markdown_cases` 和 `check_markdown_conformance` 扩展 `conformance.py`；比较全部三个字段。

在 `apps/api/tests/test_internal_api.py` 中添加一个端点测试，断言令牌认证的 POST 到 `/internal/v1/parse-markdown` 且请求体为 `[[Foo]] {{Bar}} [x](https://e.com)` 时返回 200、`link_targets == ["Foo"]`、`template_targets == ["Bar"]`、`external_links == ["https://e.com"]` 以及 `markdown-parser/1` 契约头；并断言在未设置令牌时该路由返回 404。

- [ ] **步骤 2：运行一致性测试以确认它们失败**

运行：`uv run pytest apps/parser/tests.py -k conformance -q`
预期：因引擎缺少新的夹具检查/字段而失败。

- [ ] **步骤 3：实现契约接口**

- `apps/parser/remote.py`：添加 `parse_markdown`，将 `{"markdown": text}` 发到 `/internal/v1/parse-markdown`，校验 `markdown-parser/1` 头，返回 `ParsedMarkdown`。
- `apps/api/views/internal.py`：添加 `InternalParseMarkdownRequestSerializer`（`markdown`，最大 1,000,000）和镜像解析视图的 `InternalParseMarkdownView`；包含 `template_targets`、`link_targets`、`external_links`。
- `apps/api/internal_urls.py`：路由 `parse-markdown`。
- Rust `parser.rs`：添加 `external_links: Vec<String>`；用线性扫描提取绝对 http(s) `[url label]` 链接。
- Rust `markdown.rs`：添加 `pub struct ParsedMarkdown { link_targets, template_targets, external_links }` 和 `pub fn parse_markdown(text: &str) -> ParsedMarkdown`；对绝对 http(s) 使用 `pulldown_cmark` 的 `Event::Start(Tag::Link { dest_url, .. })`，并与 `parser.rs` 共享 wikilink/template 扫描（将其设为 `pub(crate)`）。
- Rust `main.rs`：在解析响应中包含 `external_links`；添加返回 `markdown-parser/1` 的 `POST /internal/v1/parse-markdown`。
- 更新两个契约文档和 `docs/apps/parser/index.md`。

- [ ] **步骤 4：运行测试与 Rust 检查**

运行：`uv run pytest apps/parser/tests.py apps/api/tests/test_internal_api.py -q`
运行：`cargo test --manifest-path services/parser/Cargo.toml`
运行：`cargo clippy --manifest-path services/parser/Cargo.toml -- -D warnings`
预期：全部通过。

- [ ] **步骤 5：提交**

```bash
git add apps/parser apps/api docs/contracts docs/apps/parser services/parser
git commit -m "feat(parser): add markdown-facts contract and external links"
```

---

### 任务 3：链接投影、同步与重建服务

**文件：**
- 创建：`apps/core/models/link_binding.py`、`apps/core/services/links.py`、`apps/core/migrations/0008_linkbinding_externallinkbinding.py`
- 修改：`apps/core/models/__init__.py`、`apps/core/apps.py`
- 测试：`apps/core/tests/test_link_bindings.py`

**接口：**
- 消费：`get_revision_state`、`normalize_title`、`parse_wikitext`、`parse_markdown_facts`。
- 产出：
  - `LinkBinding` 和 `ExternalLinkBinding` 模型（字段按规格）。
  - `sync_link_bindings(*, page, revision, properties) -> None`（注册为 `"link_bindings"`）。
  - `rebuild_link_bindings(*, check_only: bool = False) -> LinkRebuildReport`，字段为 `pages_scanned`、`released`、`created`、`drift`。

- [ ] **步骤 1：编写会失败的模型/同步测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/core/tests/test_link_bindings.py -q`
预期：因模型/服务缺失而出现 `ImportError`。

- [ ] **步骤 3：实现模型、迁移、同步与重建**

完全按规格中的表创建模型：`LinkBinding` 带 `kind`（`link`/`transclusion` 检查约束）、唯一活跃 `(source_page, kind, namespace, normalized_title)`、按规格建立索引；`ExternalLinkBinding` 带唯一活跃 `(source_page, url)`。

在 `apps/core/services/links.py` 中：
- `_canonical_target(raw, *, default_namespace)` 实现规格中的四条
  规范化规则。链接传入 `MAIN`；transclusions 传入
  `TEMPLATE`；前导 `:` 在去掉冒号后强制为 `MAIN`。
- `_desired_references(revision)` 读取 `SlotRole.MAIN`，按
  `content_model` 分派（`wikitext` → `parse_wikitext`；`markdown` →
  `parse_markdown_facts`；其他模型 → 无引用），返回以
  `(kind, namespace, key)` 为键的 `link_rows` 和 `urls`。
- `sync_link_bindings` 释放被移除的活跃行（`released_at`、
  `released_revision`），创建缺失的行；不做删除。
- `rebuild_link_bindings` 扫描 `Page.objects.exclude(current_revision__isnull=True)`，
  计算期望/实际集合，在检查模式下不写入而返回 `drift`；
  否则以原子方式替换行并返回计数。
- 在 `CoreConfig.ready()` 中注册该同步。

生成迁移：

```bash
uv run python manage.py makemigrations core -n linkbinding_externallinkbinding
```

- [ ] **步骤 4：运行测试以确认它们通过**

运行：`uv run pytest apps/core/tests/test_link_bindings.py -q`
运行：`uv run mypy apps config`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/core/models apps/core/services/links.py apps/core/apps.py apps/core/migrations apps/core/tests/test_link_bindings.py
git commit -m "feat(core): add link and external-link projections"
```

---

### 任务 4：投影释放、恢复与重建命令

**文件：**
- 修改：`apps/core/services/pages.py`（`_release_active_projections`）
- 创建：`apps/core/management/commands/rebuild_link_bindings.py`
- 测试：`apps/core/tests/test_link_bindings.py`
- 修改：`docs/apps/core/index.md`

**接口：**
- 消费：任务 3 的模型和 `rebuild_link_bindings`。
- 产出：删除时释放、恢复时重新同步、`uv run python manage.py rebuild_link_bindings [--check]`。

- [ ] **步骤 1：编写会失败的生命周期/命令测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/core/tests/test_link_bindings.py -k "releases or restore or command" -q`
预期：失败（链接仍保持活跃；命令缺失）。

- [ ] **步骤 3：实现释放与命令**

在 `_release_active_projections` 中添加 `page.link_bindings.filter(released_at__isnull=True).update(...)`，并对 `external_link_bindings` 做同样处理。创建该命令作为薄封装，打印 `pages=… released=… created=… drift=…`，并支持 `--check`。在 `docs/apps/core/index.md` 中记录该投影、命令以及删除/恢复行为。

- [ ] **步骤 4：运行测试以确认它们通过**

运行：`uv run pytest apps/core/tests/test_link_bindings.py -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/core/services/pages.py apps/core/management/commands/rebuild_link_bindings.py apps/core/tests/test_link_bindings.py docs/apps/core/index.md
git commit -m "feat(core): release links on delete and add rebuild command"
```

---

### 任务 5：编辑时保持 `Page.redirect_target` 同步

**文件：**
- 修改：`apps/core/services/pages.py`
- 测试：`apps/core/tests/test_redirect_state.py`

**接口：**
- 消费：`properties.redirect.target_page_id`、现有的 `create_page`/`edit_page`。
- 产出：`_apply_redirect_target(page: Page, properties: dict) -> None`；`create_page` 和 `edit_page` 都在事务内调用它。

- [ ] **步骤 1：编写会失败的测试**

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

- [ ] **步骤 2：运行测试以确认它失败**

运行：`uv run pytest apps/core/tests/test_redirect_state.py -q`
预期：第一次编辑后失败（FK 仍为 `None`）。

- [ ] **步骤 3：提取并调用辅助函数**

将 `properties.get("redirect")` 块从 `create_page` 移到 `_apply_redirect_target(page, properties)`（相同的校验和 `page.save(update_fields=["redirect_target", "updated_at"])`）。在 `create_page` 中于 `create_revision` 之后调用它；在 `edit_page` 中，于 `create_revision` 之后用生效的属性调用它（提供了 `properties` 时用它，否则用 `current_properties.as_json()`）。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/core/tests/test_redirect_state.py apps/core/tests/test_pages.py apps/core/tests/test_moves.py -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/core/services/pages.py apps/core/tests/test_redirect_state.py
git commit -m "fix(core): keep redirect target in sync on edits"
```

---

### 任务 6：列表框架

**文件：**
- 创建：`apps/special/services/listings.py`、`apps/special/services/cells.py`
- 修改：`apps/special/services/__init__.py`、`docs/apps/special/index.md`
- 测试：`apps/special/tests.py`

**接口：**
- 产出：
  - `Column(key: str, label: str, kind: str)`
  - `Param(name: str, label: str, max_length: int = 255)`
  - `Listing(slug, title, description, section, columns, source, row, params=(), supports_pagination=True)`
  - `LISTINGS: dict[str, Listing]`、`get_listing(slug, registry=None)`、
    `listing_sections(registry=None)`
  - `resolve_params(listing, query_params) -> dict[str, str]`
  - 单元格辅助函数：`text_cell`、`number_cell`、`datetime_cell`、`page_cell(page)`、`title_cell(namespace, display_title)`、`revision_cell(revid)`、`url_cell(text, url)`
  - `full_title(namespace: int, title: str) -> str`

- [ ] **步骤 1：编写会失败的框架测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "registry or resolve_params or cells" -q`
预期：因 `ImportError` 而失败。

- [ ] **步骤 3：实现框架**

`cells.py` 构建 `{"text", "url"}` 字典；`full_title` 通过 `namespace_name` 返回 `Namespace:Title` 并保留空格（URL 构建原样使用标题；Django 路由接受空格）。`listings.py` 定义数据类、空的 `LISTINGS = {}` 注册表、`get_listing`、`listing_sections`（顺序：maintenance、pages、files、links、users、system）和 `resolve_params`（缺失/未知 → `""`，值会去除首尾空白并截断到 `max_length`）。目录导入在任务 7–13 中加入。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/special/tests.py -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special/services/listings.py apps/special/services/cells.py apps/special/services/__init__.py apps/special/tests.py
git commit -m "feat(special): add declarative listing framework"
```

---

### 任务 7：路由、通用视图、模板与索引

**文件：**
- 创建：`apps/webui/views/special.py`
- 创建：`apps/webui/templates/webui/special/base.html`、`index.html`、`list.html`、`action.html`、`page_info.html`、`category_tree.html`、`statistics.html`、`version.html`、`namespaces.html`
- 创建：`apps/special/services/catalog/__init__.py`、`apps/special/services/catalog/pages.py`
- 修改：`apps/special/services/listings.py`、`apps/webui/urls.py`
- 测试：`apps/webui/tests.py`
- 修改：`docs/routes/index.md`

**接口：**
- 消费：`get_listing`、`listing_sections`、`resolve_params`。
- 产出：`LISTINGS["new-pages"]` 和路由 `/special/`、`/special/maintenance/`、`POST /special/maintenance/<slug>/`、`/special/random/`、`/special/<slug>/`。

- [ ] **步骤 1：编写会失败的路由测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/webui/tests.py -k special -q`
预期：`/special/` 返回 404 而失败。

- [ ] **步骤 3：实现视图、路由与模板**

将 `new-pages` 列表添加到 `apps/special/services/catalog/pages.py`（未删除的 `Page` 行、最新的 `created_at`、页面标题单元格），并将目录导入 `LISTINGS`，以便通用路由拥有真实条目。

`special_index_view` 列出分区和定制页面；`special_listing_view` 检查 `can(user, "read")` → `HttpResponseForbidden`，解析参数，分页 50（QuerySet 或 Sequence），并将行构建为 `list[cell]`。`special_random_view` 随机挑选一个可见页面并重定向。`special_action_view` 将在任务 9 落地；现在创建路由和一个返回 405 的占位视图，以固定 URL 顺序。模板继承 `special/base.html`；`list.html` 渲染列和单元格，在分页链接中保留查询参数，并显示 `empty_message`。更新 `docs/routes/index.md`。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/webui/tests.py -k special -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/webui/views/special.py apps/webui/templates/webui/special apps/webui/urls.py apps/webui/tests.py docs/routes/index.md
git commit -m "feat(webui): add special page routes and listing view"
```

---

### 任务 8：第一阶段列表

**文件：**
- 创建：`apps/special/services/catalog/__init__.py`、`apps/special/services/catalog/pages.py`
- 修改：`apps/special/services/listings.py`
- 测试：`apps/special/tests.py`
- 修改：`docs/apps/special/index.md`

**接口：**
- 消费：框架、`LinkBinding`、`Page.redirect_target`、`TitleBinding`、`Block`。
- 产出 `LISTINGS["broken-redirects"]`、`["lonely-pages"]`、`["blocks"]`（数据来源见规格）。

- [ ] **步骤 1：编写会失败的数据测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "broken_redirects or lonely_pages or blocks_list" -q`
预期：这些 slug 返回 404 而失败。

- [ ] **步骤 3：实现这四个列表**

- `broken-redirects`：`redirect_target__is_deleted=True`、自重定向，或目标没有活跃主 `TitleBinding` 的未删除重定向（使用 `Exists` 配合 `OuterRef("redirect_target")`）。
- `lonely-pages`：主命名空间下未删除、非重定向的页面，其活跃主键没有来自未删除源页面的活跃 `kind=link` 入站 `LinkBinding`；用 `Subquery` 注解页面键并使用 `Exists`；在可行时通过比较源页面 id 排除自链接。
- `blocks`：活跃行（`start_at <= now`、`unblocked_at IS NULL`、`is_deleted=False`，以及 `expires_at IS NULL OR expires_at > now`），带 `target=user|ip|range` 和 `autoblock=1` 过滤器；列为 target、reason、issuer、start、expiry。

在 `docs/apps/special/index.md` 中记录这四个页面。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/special/tests.py apps/webui/tests.py -k "special or broken_redirects or lonely or blocks" -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special/services/catalog apps/special/services/listings.py apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add maintenance listings"
```

---

### 任务 9：维护操作与 GC 服务重构

**文件：**
- 创建：`apps/special/services/maintenance.py`、`apps/core/services/gc.py`
- 修改：`apps/core/management/commands/gc_content.py`、`apps/webui/views/special.py`、`apps/webui/templates/webui/special/action.html`、`apps/special/services/operations.py`
- 测试：`apps/special/tests.py`、`apps/core/tests/test_gc.py`
- 修改：`docs/apps/special/index.md`

**接口：**
- 产出：
  - `GcReport(orphaned: int, bytes_reclaimed: int, deleted: int)` 和 `gc_unreferenced_content(*, check_only=False, batch_size=500) -> GcReport`
  - `MaintenanceAction(slug, label, description, supports_check, requires_confirm, run)`
  - `MAINTENANCE_ACTIONS: dict[str, MaintenanceAction]`
  - `POST /special/maintenance/<slug>/`，带 `mode=check|run`，GC 运行需 `confirm=yes`。

- [ ] **步骤 1：编写会失败的操作测试**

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

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "action or gc_run" -q`
预期：失败（占位视图对 POST 返回 405；服务缺失）。

- [ ] **步骤 3：实现 GC 服务、操作注册表与视图**

将扫描/删除循环从 `gc_content.py` 移到 `apps/core/services/gc.py`；命令打印相同的消息形状并调用该服务。为规格中的六个操作构建 `MAINTENANCE_ACTIONS`，每个操作调用其现有的重建服务并传入 `check_only=mode == "check"`，或调用 `gc_unreferenced_content`。将每个结果归一化为 `dict[str, int | str]`：title/category/file/link 返回报告数据类（`__dict__`），`rebuild_template_bindings` 返回 `int`（记录为 `previous`）。操作视图：要求 `can(user, "import")`，要求 POST，解析 `mode`，对 GC 运行强制执行 `confirm`，调用操作，渲染报告，并在 `run` 时用短事件名和报告计数调用一次 `record_operation`。`record_operation` 不新增模式变更。更新操作模板以显示 check/run 表单和 CSRF 令牌。

- [ ] **步骤 4：运行测试与 lint**

运行：`uv run pytest apps/special/tests.py apps/core/tests/test_gc.py -q`
运行：`uv run pytest apps/webui/tests.py -k special -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special/services apps/core/services/gc.py apps/core/management/commands/gc_content.py apps/webui/views/special.py apps/webui/templates/webui/special/action.html apps/special/tests.py apps/core/tests/test_gc.py docs/apps/special/index.md
git commit -m "feat(special): add permission-gated maintenance actions"
```

---

### 任务 10：第二阶段页面列表

**文件：**
- 修改：`apps/special/services/catalog/pages.py`、`apps/special/services/listings.py`
- 测试：`apps/special/tests.py`
- 修改：`docs/apps/special/index.md`

**接口：**
- 产出列表：`all-pages`、`redirects`、`double-redirects`、`protected-pages`、`protected-titles`、`short-pages`、`long-pages`、`most-revisions`、`most-categories`、`uncategorized-pages`、`categories`、`category-tree`（定制）、`page-info`（定制）。

- [ ] **步骤 1：编写会失败的测试**

覆盖：`all-pages` 前缀过滤、`double-redirects` 只列链式重定向、`protected-pages` 活跃级别、`short-pages` 按 `Content.size` 排序、`uncategorized-pages` 排除已分类页面、`page-info` 显示保护/分类、`category-tree` 将子分类嵌套在父分类下。使用 `make_page`、`protect_page` 和分类属性。

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "all_pages or double_redirects or protected or short_pages or uncategorized or page_info or category_tree" -q`
预期：返回 404 而失败。

- [ ] **步骤 3：实现这些列表**

对大小和计数使用 annotate/Subquery；遵循规格中的数据来源。`category-tree` 和 `page-info` 通过任务 7 中的定制模板渲染（将两个视图添加到 `apps/webui/views/special.py`，并在通用 `/special/<slug>/` 路由之前注册它们的路由）。保持所有查询的 `select_related`/`prefetch_related` 干净。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/special/tests.py -k "page or redirect or protected or category" -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special apps/webui/views/special.py apps/webui/urls.py apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add page and category reports"
```

---

### 任务 11：第二阶段文件与模板列表

**文件：**
- 创建：`apps/special/services/catalog/files.py`
- 修改：`apps/special/services/listings.py`
- 测试：`apps/special/tests.py`
- 修改：`docs/apps/special/index.md`

**接口：**
- 产出列表：`files`、`new-files`、`unused-files`、`duplicate-files`、`media-statistics`、`mime-search`、`most-linked-files`、`unused-templates`、`most-transclusions`、`unused-categories`。

- [ ] **步骤 1：编写会失败的测试**

使用 `File.objects.create(title=…, storage_key=…, original_name=…, sha1=…, mime_type=…)` 创建文件，通过包含 `[[File:Used.png]]` 的页面链接其中一个（修订事务会同步 `FileUsageBinding`），然后断言：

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

另外断言：`media-statistics` 聚合 MIME 计数/字节数；`unused-templates` 排除被嵌入的 `Template:Box`；`unused-categories` 排除有活跃成员的分类。

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "files or templates or categories" -q`
预期：返回 404 而失败。

- [ ] **步骤 3：实现**

按规格，文件比较使用 Python 侧规范化的标题键（小集合）；分组报告返回 `Sequence`；MIME 搜索会校验并裁剪 `mime` 参数。`most-linked-files` 对活跃 `FileUsageBinding` 键分组并映射到活跃文件。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/special/tests.py -k "files or templates or categories" -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add file and template reports"
```

---

### 任务 12：第二阶段用户、管理与系统页面

**文件：**
- 创建：`apps/special/services/catalog/users.py`、`apps/special/services/catalog/system.py`
- 修改：`apps/special/services/listings.py`、`apps/webui/views/special.py`、`apps/webui/urls.py`
- 测试：`apps/special/tests.py`
- 修改：`docs/apps/special/index.md`

**接口：**
- 产出列表：`active-users`、`user-contributions`、`users`、`groups`、`log`；定制页面 `statistics`、`version`、`namespaces`，以及 `random`（已路由）。

- [ ] **步骤 1：编写会失败的测试**

断言 `active-users` 包含最近的编辑者并排除不活跃账户；`user-contributions?user=<name>` 列出该用户的修订；`groups` 显示权限计数；`statistics`/`version`/`namespaces` 返回 200；`/special/random/` 重定向到一个页面 URL。

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "active_users or contributions or groups or statistics or version or namespaces or random" -q`
预期：返回 404 而失败。

- [ ] **步骤 3：实现**

对活跃用户和贡献使用 `Revision` 聚合，对组使用 `Group`/`Permission`，对日志列表使用 `OperationLog`，统计使用简单计数；version 读取 `django.get_version()` 和 `platform.python_version()`；namespaces 使用 `namespaces_info()`；random 在 SQLite 上按计数/偏移从 `visible_pages` 中选取，而不是用 `order_by("?")`。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/special/tests.py -k "users or groups or statistics or version or namespaces or random" -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special apps/webui/views/special.py apps/webui/urls.py apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add user and system reports"
```

---

### 任务 13：第三阶段依赖链接的列表

**文件：**
- 创建：`apps/special/services/catalog/links.py`
- 修改：`apps/special/services/listings.py`
- 测试：`apps/special/tests.py`
- 修改：`docs/apps/special/index.md`

**接口：**
- 产出列表：`wanted-pages`、`wanted-categories`、`wanted-files`、`wanted-templates`、`what-links-here`、`most-linked-pages`、`related-changes`、`external-link-search`、`lonely-talk-pages`。

- [ ] **步骤 1：编写会失败的测试**

- Wanted pages：来自两个页面的 `[[Missing]]` 出现且计数为 2；创建该页面后它消失。
- Wanted categories/files/templates：未解析的 `properties.categories`、`[[File:…]]` 和 `{{Tpl}}` 出现；解析后它们消失。
- `what-links-here?title=Target` 列出链接页面。
- `most-linked-pages` 按入站计数排序。
- `related-changes?title=Hub` 包含对 Hub 所链接页面的修订。
- `external-link-search?q=example` 找到该 URL。
- `lonely-talk-pages` 列出未被链接的 `Talk:Foo` 页面。

- [ ] **步骤 2：运行测试以确认它们失败**

运行：`uv run pytest apps/special/tests.py -k "wanted or links_here or most_linked or related or external" -q`
预期：返回 404 而失败。

- [ ] **步骤 3：实现**

将 `LinkBinding` 与活跃 `TitleBinding` 连接以进行解析；用 `Count` 对 wanted 行分组；`what-links-here` 规范化提供的标题并过滤未删除的源页面；`related-changes` 加载出站链接、解析目标，并获取 `now - 30 days` 以来的修订；外部搜索过滤活跃的 `ExternalLinkBinding.url__icontains=q`。

- [ ] **步骤 4：运行测试**

运行：`uv run pytest apps/special/tests.py -k "wanted or links or linked or related or external" -q`
预期：通过。

- [ ] **步骤 5：提交**

```bash
git add apps/special apps/special/tests.py docs/apps/special/index.md
git commit -m "feat(special): add link-graph reports"
```

---

### 任务 14：文档、ADR 与完整验证

**文件：**
- 创建：`docs/arch/decisions/0016-link-graph-projections.md`
- 修改：`docs/arch/decisions/index.md`、`docs/apps/special/index.md`、`docs/apps/core/index.md`、`docs/apps/parser/index.md`、`docs/routes/index.md`、`docs/todo.md`、`docs/arch/apps.md`、`CLAUDE.md`

**接口：**
- 消费：以上全部。

- [ ] **步骤 1：编写 ADR 并全面更新文档**

ADR 0016 记录：链接图作为可重建投影；通过 `(namespace, normalized_title)` 对活跃 `TitleBinding` 进行解析；外部链接作为兄弟投影；同步时进行规范化；重定向状态同步作为前置条件。从 `docs/todo.md` 中移除已实现的特殊页面后续项，保留软 IP 封禁/保护通知/段落编辑器 UI，并将文件分类和全局/中央页面加入非目标。更新 CLAUDE.md 的应用地图、投影列表、命令列表和注意事项。

- [ ] **步骤 2：运行完整验证套件**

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

预期：lint/类型/测试全部通过且覆盖率不低于 85%；Rust 通过；全新数据库的组计数不变（`user:3, autoconfirmed:5, sysop:9, interface-admin:3, bot:3, suppress:2, bureaucrat:2`）。

- [ ] **步骤 3：提交并推送**

```bash
git add docs CLAUDE.md
git commit -m "docs: record special pages, link projections and ADR 0016"
git push
```

---

## 自审说明

- 规格覆盖：解析器事实（任务 1–2）、投影与规范化（3–4）、重定向修复（5）、框架/路由（6–7）、所有目录条目（8–13）、文档/ADR（14）。
- 类型一致性：`rebuild_link_bindings` 在各处都返回 `LinkRebuildReport`；`parse_markdown_facts` 与 `parse_markdown` 名称一致；listing 的 source 返回 `QuerySet | Sequence`。
- 五个审查重点项分别对应任务 1、3、5、7/8 和 9 中的测试。
