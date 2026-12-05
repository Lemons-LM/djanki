# 特殊页面与链接图投影 — 设计

日期：2026-12-05
状态：已实现（2026-12-05）
范围：`apps.special`、`apps.core`（链接投影）、`apps.parser`、
`apps.webui`、docs/contracts、ADR 0016

## 意图

`apps.special` 目前只拥有操作日志（`GET /api/v1/operations/`）。
`docs/apps/special/index.md` 承诺提供管理列表、维护入口和封禁列表 UI；这些都不存在。本工作填补该空白，并实现 Djanki 数据模型无需新子系统即可支持的 MediaWiki 特殊页面。

用户要求一次完成三个阶段：

1. 最初的四个维护页面，加上维护命令入口；
2. 由数据支持的特殊页面（受保护页面、重定向、未使用的文件/模板/分类、短页面/长页面、most-* 排行、文件报告、用户/管理员报告、系统信息）；
3. 依赖链接的页面（孤立页面、需要的页面/分类/文件/模板、链入页面、链接最多的页面、相关更改、外部链接搜索）。

## 目标

- 在 `/special/` 下提供一套浏览器特殊页面，每个列表都使用真实数据。
- 可重建的链接图（`LinkBinding`）和外部链接投影（`ExternalLinkBinding`），使依赖链接的页面在读取时从不扫描页面文本。
- 可从 Web UI 调用的维护动作（`rebuild_title_bindings`、`rebuild_category_bindings`、`rebuild_link_bindings`、`rebuild_file_usage`、`rebuild_template_bindings`、`gc_content`），带权限、CSRF 和审计日志。
- 更新契约与文档，使解析器/搜索的对等规则持续成立。

## 非目标

- 全局/中心认证、全局封禁/用户组/账户、OAuth 客户端注册、2FA、小工具、TimedText、Lint、跨 wiki 数据、Wikidata、上传向导、消歧义/跟踪分类、群发消息、编辑恢复、Scribunto/Lua。
- 文件分类和 `未分类的文件`：`File` 不是 `Page`，没有分类模型；添加分类是独立功能。
- `孤立媒体文件页`：文件描述页由 `File` 行合成，而非 `Page` 行；`unused-files` 是对应的报告。
- 新列表的 REST 端点。交付物是浏览器页面；现有的操作日志 REST 端点保持不变。
- MediaWiki `Special:` URL 别名。原生路由保持 `/special/<slug>/`。

## 约束

- 所有写入都在 `transaction.atomic()` 内经由服务完成；列表是只读的，不新增写入路径。
- 每张表只有一个写入组件：链接投影由 `core` 在 `create_revision` 内写入，与现有的文件使用和模板投影一致。
- 投影可重建并保留释放历史；行永不删除。
- SQLite 与 PostgreSQL 必须行为一致；不做 SQL 侧标题规范化。
- 仓库规则：每个函数都有 docstring，文档位于 `docs/` 下，ruff/black 行宽 100，`mypy apps config`，pytest 覆盖率门槛 85%。
- 脏编辑不得破坏：现有投影会对同一修订解析三次（文件使用、模板、链接）。目前接受这一做法；共享解析缓存是后续事项。

## 考虑过的方案

1. **为孤立/需要页面提供链接数据。**
   - 新增 `LinkBinding` 投影（已选）。与 `TitleBinding`、`CategoryBinding`、`FileUsageBinding`、`TemplateBinding` 一致；读取开销小；需要迁移、同步、重建命令以及 Markdown 的解析器事实。
   - 按请求扫描当前修订。无需 schema 变更，但每个视图都要 O(pages) 解析，且违背仓库的读路径规则。
   - 推迟孤立/需要页面。被用户拒绝。

2. **列表实现。**
   - 声明式列表注册表加一个通用视图/模板（已选）。约 40 个页面共享分页、权限、可见性和渲染。
   - 每个页面一个视图和模板。重复且容易漂移。

3. **Markdown 链接事实。**
   - 用 Markdown 事实操作和版本化契约扩展解析器边界（已选）。保持引擎可替换（Python + Rust）。
   - 在边界外使用仅 Python 的正则。更廉价，但破坏组件契约。

4. **维护执行。**
   - 从视图进行进程内服务调用（已选）。现有的 `gc_content` 命令逻辑移入服务，使 CLI 和 Web 共用一条路径。
   - 通过 shell 调用 `manage.py`。增加进程边界，更难测试和报告结果。

## 设计

### 1. 解析器事实

`apps/core/services/parser.py`：

- 向 `ParsedWikitext` 添加 `external_links: list[str]`（附加式 parse-v1 字段）。
- 添加 `ParsedMarkdown`，包含 `link_targets: list[str]`、
  `template_targets: list[str]` 和 `external_links: list[str]`。
- 向 `WikitextParser` 协议和模块边界（`parse_markdown_facts`）添加
  `parse_markdown(text) -> ParsedMarkdown`。
- Markdown wiki 链接使用与渲染器相同的 `[[target|label]]` 语法；
  Markdown 嵌入使用与模板预处理器相同的 `{{...}}` 语法。
- `external_links` 只表示绝对的 `http`/`https` URL：Markdown 侧的内联
  `[label](https://…)` 链接和自动链接 `<https://…>`，
  wikitext 侧的 `[https://… label]`。图片、相对链接、片段、
  `mailto:` 及其他 scheme 均排除。两种实现返回相同顺序（文档顺序）、去重的列表；这条规则由新的契约
  fixture 固定。

`apps/parser/engine.py`：regex 引擎使用现有 wikilink 正则加 markdown-it 行内 token 实现 `parse_markdown`；wikitext 解析器也返回 `external_links`。

`apps/parser/remote.py`：`parse_markdown` 调用 `POST /internal/v1/parse-markdown`。

`services/parser`（Rust）：在 `/internal/v1/parse` 中暴露 `external_links`；添加
`/internal/v1/parse-markdown`，使用 pulldown-cmark 事件返回 Markdown 事实。新增 fixture 和一致性测试。

契约：

- `docs/contracts/parse-v1.md`：记录 `external_links`（附加式）。
- 新增 `docs/contracts/parse-markdown-v1.md`，契约名 `markdown-parser`，
  版本 1：请求 `{"markdown": "..."}`，响应
  `{"link_targets": [...], "template_targets": [...],
  "external_links": [...]}`。
- 签入的 fixture 位于 `apps/parser/contracts/` 下；一致性套件扩展了
  markdown 解析器检查。

### 2. 链接投影

`apps/core/models/link_binding.py` 中的新模型：

`LinkBinding`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `source_page` | FK `Page`（`PROTECT`，`related_name="link_bindings"`） | 包含该引用的页面。 |
| `kind` | `CharField(16)` + check 约束 | `link` 表示 `[[...]]`，`transclusion` 表示 `{{...}}`。 |
| `namespace` | `PositiveSmallIntegerField` | 目标命名空间，已规范化。 |
| `display_title` | `CharField(255)` | 按书写形式的目标（去掉命名空间前缀）。 |
| `normalized_title` | `CharField(255)` | 来自 `apps.core.titles` 的规范化键。 |
| `created_revision` | FK `Revision`（`PROTECT`） | 引入该链接的修订。 |
| `released_revision` | FK `Revision`（`PROTECT`，null） | 移除该链接的修订。 |
| `created_at` / `released_at` | datetime | `released_at IS NULL` 表示活跃。 |

约束：活跃记录唯一 `(source_page, kind, namespace, normalized_title)`；
索引 `(kind, namespace, normalized_title, released_at)` 和
`(source_page, released_at)`。

`ExternalLinkBinding`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `source_page` | FK `Page`（`PROTECT`，`related_name="external_link_bindings"`） | |
| `url` | `CharField(2048)` | 绝对 URL，按页面去重。 |
| `created_revision` / `released_revision` / 时间戳 | 相同模式 | |

约束：活跃记录唯一 `(source_page, url)`；索引 `(url, released_at)`。

两个模型都由 `apps/core/services/links.py` 写入：

- `sync_link_bindings(page, revision, properties)`：读取主槽位，按
  `content_model` 分派，提取 `link_targets`/`template_targets` 和 `external_links`，
  对每个目标规范化并归一化，去重，释放被移除的行（从不删除），
  创建新行。通过 `CoreConfig.ready()` 中的
  `apps.core.projections.register_projection_sync` 注册。
- `rebuild_link_bindings(check_only=False)` 返回一个报告 dataclass
  （`pages_scanned`、`released`、`created`、`drift`）；`--check` 报告有差异的行数。
- `pages.py` 中的 `_release_active_projections` 在删除时也会释放链接和外部链接
  绑定；`restore_page` 已经调用 `sync_projections`，会重新创建它们。

**目标规范化**发生在 `sync_link_bindings` 中，而不是解析器事实中
（除附加的 `external_links` 字段外，parse-v1 保持不变）：

1. 去除首尾空白；剥离 `#fragment` 后缀；剥离后为空的目标丢弃
   （纯章节链接不是页面引用）。
2. 注意开头的 `:` 并将其移除；它在命名空间解析后强制为主命名空间
   （`[[:Category:Foo]]` 引用分类页面，`{{:Foo}}` 嵌入主命名空间的页面）。
3. 在归一化之前将 `Image:` 别名映射为配置的 `File` 命名空间名称
   （`[[Image:Foo]]` 是文件引用）。
4. 对 `kind=link` 使用 `normalize_title(raw, MAIN)` 归一化，对
   `kind=transclusion` 使用 `normalize_title(raw, TEMPLATE)`，但开头冒号会强制为 `MAIN`。跳过无效标题。存储归一化后的
   `namespace`/`normalized_title`，以及去除片段和开头冒号的 `display_title`。

没有 `target_page` FK：解析始终与活跃 `TitleBinding`
行连接。这样可避免标题被创建、移动或删除时产生过期的目标。

**重定向状态修复。**`Page.redirect_target` 目前只由
`create_page` 从 `properties.redirect` 写入；`edit_page` 可以修改同一属性
而不更新该 FK，因此对已编辑的页面，重定向列表会是错误的。
本工作新增共享的 `_apply_redirect_target(page, properties)` 辅助函数，由
`create_page` 和 `edit_page` 在写事务内共同使用：校验
目标存在且不是页面自身，设置 FK，或在属性被移除时清空它。
`create_page` 保持当前行为；`edit_page` 获得同样的
同步。无需迁移或回填（对目前创建的页面，属性和 FK 已经一致）；
有一个测试覆盖通过 `edit_page` 添加、改目标和移除。

### 3. 列表框架

`apps/special/services/listings.py`：

- `Column(key, label, kind)`，kind 取值为 `text`、`number`、`datetime`、`page`、
  `user`、`title`、`revision`、`file`、`url`。
- `Listing(slug, title, description, section, columns, source, row, params,
  empty_message)`，其中 `source(request, params)` 返回 `QuerySet` 或普通
  `Sequence`（分组/Python 侧结果），`row(obj) -> list[dict]` 生成
  预格式化的单元格（`{"text", "url"}`）。
- `LISTINGS: dict[str, Listing]` 和用于索引的 `listing_sections()`。
- `get_listing(slug)`、`resolve_params(listing, request.query_params)`。
- 所有列表查询都按调用者过滤：`is_deleted`/`is_suppressed`
  和 `can_view_deleted`/`can_review_suppressed`，与 `visible_pages` 一致。

有五个页面不符合表格列表契约，使用定制视图和
模板：`category-tree`（嵌套树）、`page-info`（多分区摘要）、
`statistics`、`version` 和 `namespaces`。`random` 是重定向视图，不是
列表。其余一切，包括分组报告（`media-statistics`、
`duplicate-files`）和 Python 侧集合差集（`unused-files`），都使用
通用注册表并以 `Sequence` 作为结果。

`apps/webui/views/special.py`：

- `special_index_view`：`GET /special/` 列出分区和页面。
- `special_listing_view`：`GET /special/<slug>/` 查找注册表，检查
  `can(user, "read")`，每页 50 条分页，渲染 `webui/special/list.html`。
- `special_maintenance_view`：`GET /special/maintenance/` 列出动作。
- `special_action_view`：`POST /special/maintenance/<action>/`；需要
  `can(user, "import")`；`mode=check|run`；`gc-content` 在 `run` 时额外需要
  `confirm=yes`；渲染 `webui/special/action.html` 并附报告，且在 `run` 时
  发出 `maintenance.*` 操作日志条目。
- `special_random_view`：`GET /special/random/` 重定向到随机可见页面。

`apps/webui/urls.py` 中的路由：

```
special/                         index
special/maintenance/             actions index
special/maintenance/<slug:action>/   POST
special/random/                  redirect
special/<slug:listing>/          generic listing
```

顺序很重要：维护和随机路由位于通用 slug
路由之前。

模板位于 `apps/webui/templates/webui/special/` 下：`base.html`、`index.html`、
`list.html`、`action.html`。`base.html` 承载共享导航和页面框架；
现有模板保持不变。

### 4. 目录

分区：维护、页面、文件、链接、用户与管理。

| 路由（`/special/…`） | 列出内容 | 来源 |
| --- | --- | --- |
| `new-pages/` | 最新的活跃页面 | `Page.created_at` |
| `broken-redirects/` | 目标已删除或没有活跃标题绑定的活跃重定向 | `Page.redirect_target`、`TitleBinding` |
| `double-redirects/` | 目标本身是重定向的重定向 | `Page.redirect_target` 连接 |
| `redirects/` | 所有带目标的活跃重定向 | `Page.redirect_target` |
| `lonely-pages/` | 没有活跃入链的主命名空间活跃页面 | `LinkBinding` |
| `lonely-talk-pages/` | 没有活跃入链的讨论命名空间活跃页面 | `LinkBinding`，内置讨论命名空间 |
| `protected-pages/` | 具有活跃保护的页面（动作、级别、到期） | `PageProtection` |
| `protected-titles/` | 受保护页面上的活跃主标题 | `TitleBinding`、`PageProtection` |
| `page-info/?title=` | 单个页面的 id、命名空间、修订数、大小、保护、分类、模板、文件、链接计数 | 选择器 + 投影 |
| `all-pages/?prefix=&namespace=` | 活跃主标题，按字母顺序 | `TitleBinding` |
| `short-pages/` | 按主槽位大小升序排列的活跃页面 | `RevisionSlot` → `Content.size` |
| `long-pages/` | 同上，降序 | 同上 |
| `most-revisions/` | 按 `revision_count` 排序的页面 | `Page` |
| `most-categories/` | 按活跃分类数排序的页面 | `CategoryBinding` |
| `uncategorized-pages/` | 没有活跃分类的主命名空间活跃页面 | `CategoryBinding` |
| `unused-categories/` | 没有成员的活跃分类页面 | `TitleBinding`、`CategoryBinding` |
| `categories/` | 带成员计数的分类页面 | `CategoryBinding` |
| `category-tree/` | 嵌套在父分类下的分类页面，深度 ≤ 5 | `CategoryBinding` |
| `files/` | 活跃文件 | `File` |
| `new-files/` | 最新文件 | `File.created_at` |
| `unused-files/` | 没有活跃使用的活跃文件 | `FileUsageBinding` |
| `duplicate-files/` | 共享同一 SHA-1 的文件 | `File.sha1` |
| `media-statistics/` | 每种 MIME 类型的数量和字节数 | `File` |
| `mime-search/?mime=` | 按 MIME 子串匹配的文件 | `File.mime_type` |
| `most-linked-files/` | 按活跃使用次数排序的文件 | `FileUsageBinding` |
| `unused-templates/` | 从未被嵌入的活跃模板页面 | `TemplateBinding` |
| `most-transclusions/` | 按活跃嵌入次数排序的模板页面 | `TemplateBinding` |
| `wanted-pages/` | 未解析的主命名空间链接目标，按计数 | `LinkBinding`（`kind=link`，命名空间 0）∖ `TitleBinding` |
| `wanted-categories/` | 分类页面不存在的分类成员关系 | `CategoryBinding` 键 ∖ `TitleBinding`（命名空间 14） |
| `wanted-files/` | 文件记录不存在的文件链接 | `FileUsageBinding` 键 ∖ 活跃 `File` 标题 |
| `wanted-templates/` | 未解析的嵌入目标 | `LinkBinding`（`kind=transclusion`，命名空间 10）∖ `TitleBinding` |
| `what-links-here/?title=` | 指向某个标题的活跃链接 | `LinkBinding`（`kind=link`） |
| `most-linked-pages/` | 按入链数排序的已解析标题 | `LinkBinding`（`kind=link`）连接 `TitleBinding` |
| `related-changes/?title=` | 最近 30 天内对某个页面所链接页面的修订 | `LinkBinding`、`Revision` |
| `external-link-search/?q=` | 按 URL 子串匹配的活跃外部链接 | `ExternalLinkBinding` |
| `blocks/?target=&autoblock=` | 活跃的用户/IP/网段封禁 | `Block` |
| `active-users/?days=30` | 窗口内有修订的用户，按编辑数排序 | `Revision` |
| `user-contributions/?user=` | 某个用户的修订，按从新到旧排序 | `Revision` |
| `users/` | 账户及其用户组 | `WikiUser` |
| `groups/` | 用户组及权限计数 | `Group`、`Permission` |
| `log/` | 带目标/事件/时间筛选的操作日志 | `OperationLog` |
| `statistics/` | 页面、修订、文件、用户和封禁计数 | 模型 |
| `version/` | Django/Python 版本和应用版本 | 运行时设置 |
| `namespaces/` | 配置的命名空间注册表 | `apps.core.namespaces` |
| `maintenance/` | 重建和 GC 动作 | 服务调用 |

列表中容易出错的细节：

- **损坏的重定向**：目标已删除（`redirect_target__is_deleted=True`）、目标
  没有活跃 `TitleBinding`，或自重定向。已隐藏的目标只向
  有 `can_view_deleted` 的调用者显示。
- **孤立页面**：其活跃主标题键没有任何来自活跃源页面的活跃入链
  `LinkBinding` 的活跃页面。自链接不计为入链。
- **需要的页面**：将 `kind=link` 的活跃 `LinkBinding` 行按
  `(namespace, normalized_title)` 分组，排除存在任何活跃 `TitleBinding` 的键。
  计数是跨不同源页面的链接出现次数。`what-links-here`、
  `most-linked-pages`、`lonely-pages` 和 `related-changes` 也使用
  `kind=link`；嵌入不是入链页面链接。
- **需要的分类**：Djanki 的分类成员关系是 `properties.categories`
  列表，投影到 `CategoryBinding`；文本 `[[Category:…]]` 链接会渲染但不
  授予成员关系。因此该报告是缺活跃分类命名空间 `TitleBinding` 的活跃 `CategoryBinding` 键，
  而不是 `LinkBinding` 查询。
- **需要的文件**：`FileUsageBinding` 以规范化标题为键，记录
  每个解析出的文件链接（无论是否解析成功）；在 Python 中将其活跃键与活跃
  `File` 标题比较（文件数很少，且按仓库规则标题规范化在
  Python 侧进行）。
- **需要的模板**：`TemplateBinding` 无法存储未解析的嵌入
  （其 `template_page` FK 是必填的），因此新 `LinkBinding` 中的 `kind=transclusion` 行才是来源；
  排除模板命名空间中存在活跃 `TitleBinding` 的键。
- **未使用文件**：以与需要的文件相同的方式比较活跃文件集和活跃使用键集，
  取反。
- **分类树**：行来自 `CategoryBinding`，其中*源页面*位于
  分类命名空间；构建子→父边并渲染有界嵌套。
- **相关更改**：加载源页面的活跃出链，通过 `TitleBinding`
  解析，然后获取截止时间以来的修订；按调用者权限排除已删除
  和已隐藏页面。
- **页面信息**：使用现有的 `resolve_title` 解析标题；所有分区
  都来自投影，不扫描文本。

### 5. 维护动作

`apps/special/services/maintenance.py`：

- `MAINTENANCE_ACTIONS: dict[str, MaintenanceAction]`，包含 `slug`、`label`、
  `description`、`supports_check`、`requires_confirm`、`run(check_only)`。
- 动作：`rebuild-title-bindings`、`rebuild-category-bindings`、
  `rebuild-link-bindings`、`rebuild-file-usage`、`rebuild-template-bindings`、
  `gc-content`。
- `gc_content` 逻辑从 `apps/core/management/commands/gc_content.py`
  移入 `apps/core/services/content.py`（或新的 `gc.py`），返回报告
  dataclass；该命令变为薄封装。任何缺少可调用服务的重建辅助函数
  同样处理（当前所有命令都已调用服务）。
- 视图在进程内调用服务；`mode=check` 传入 `check_only=True`；
  `mode=run` 执行写入。
- 审计直接使用 `apps.special.services.operations.record_operation`（
  special 应用拥有 `OperationLog`；无需新的钩子名，
  且 `emit_operation` 会拒绝未注册的事件）。事件名保持在现有
  32 字符字段内，并在 `details` 中携带 slug：`maintenance.title_bindings`、
  `maintenance.category_bindings`、`maintenance.link_bindings`、
  `maintenance.file_usage`、`maintenance.template_bindings`、
  `maintenance.gc_content`。`target_type="maintenance"`、`target_id=None`、
  `target_title` 为动作标签，`details` 保存报告计数。
- 权限：`core.import_data`（管理员）。列表页面需要 `core.read`。
  `gc-content` 在 `run` 时额外需要 `confirm=yes`。

### 6. 可见性与安全

- 列表调用一次 `can(user, "read")`，并使用
  `can_view_deleted` / `can_review_suppressed` 过滤已删除/已隐藏行，与 `visible_pages` 一致。
- 调用方提供的参数（`prefix`、`title`、`user`、`mime`、`days`、`q`）会校验并限制长度；未知值产生空列表而非错误。
- 动作仅限 POST，受 CSRF 保护、权限检查并审计。对动作路由的 GET
  返回 405。
- 任何拥有 `core.read` 的人都可以读取特殊页面索引。

### 7. 测试

- `apps/core/tests/test_link_bindings.py`：wikitext 和 Markdown 链接/嵌入
  提取，片段/开头冒号/`Image:` 规范化，去重，
  编辑/删除时释放，恢复，重建 `--check` 漂移，外部链接，
  `edit_page` 的重定向目标添加/改目标/移除。
- `apps/parser/tests.py`：wikitext `external_links`；Markdown 事实；`parse-markdown-v1` 的一致性。
- `services/parser`：新的 Rust 一致性测试和端点测试。
- `apps/special/tests.py`：注册表冒烟测试（每个列表对读者都返回 200），
  针对损坏重定向、孤立页面、需要的页面、未使用的文件/模板/分类、封禁、
  页面信息，以及每个维护动作的定向正确性测试（权限拒绝、GET 405、
  check 与 run、GC 确认、操作日志）。
- `apps/webui/tests.py`：特殊页面索引链接、分页、已隐藏内容的可见性、
  动作上的 CSRF。
- 仅在某个列表值得设定查询预算时更新 `tests/test_performance.py`；
  绝不要为了掩盖 N+1。

### 8. 文档

- `docs/apps/special/index.md`：将后续事项部分替换为实现后的
  目录、路由、权限和动作。
- `docs/routes/index.md`：添加 `/special/` 路由。
- `docs/apps/core/index.md`：`LinkBinding`、`ExternalLinkBinding`、
  `rebuild_link_bindings`、删除/恢复行为。
- `docs/apps/parser/index.md` 和 `docs/contracts/`：外部链接、Markdown 事实、
  新契约。
- `docs/todo.md`：移除特殊页面后续事项；保留软 IP 封禁、
  保护通知和段落编辑器 Web UI；将文件分类、
  全局/中心页面及其他被排除项加入非目标。
- `CLAUDE.md`：应用映射（`special`）、投影列表、命令、坑点。
- ADR `0016-link-graph-projections.md`：链接图作为可重建投影、
  按键归一化解析、外部链接作为同级投影。

## 构建器评审后解决的项

- 需要的模板来自 `LinkBinding(kind=transclusion)`；需要的分类
  来自 `CategoryBinding`；需要的文件来自与 `File` 比较的 `FileUsageBinding`。仅用单一链接来源会静默产生错误报告。
- 重定向列表的准确性完全取决于 `Page.redirect_target`，因此修复了修订
  写路径，使其与 `properties.redirect` 保持同步。
- 目标规范化（片段、开头冒号、`Image:` 别名）放在
  链接同步服务中，使 parse-v1 除附加字段外保持稳定。
- 维护审计通过 `record_operation` 直接记录短事件；
  无需钩子注册或 `OperationLog` 字段变更。
- 列表注册表接受 `QuerySet` 或 `Sequence`；五个非表格页面
  是定制视图。
- 外部链接仅限绝对的 `http`/`https`，排除图片、相对
  链接、片段和 `mailto:`。

## 实施顺序

1. 解析器事实 + 契约（Python、Rust、一致性、文档）。
2. 链接投影 + 迁移 + 同步/释放/恢复 + 重建命令 + ADR。
3. 列表框架 + 路由 + 模板 + 阶段 1 页面 + 维护动作。
4. 其余阶段 2 页面。
5. 依赖链接的阶段 3 页面 + 外部链接搜索。
6. 文档梳理、完整测试/lint/类型检查、全新数据库检查、提交并推送。

## 留给构建器的事项

- 列的选择、标签和模板样式。
- 页面大小（默认 50）以及保持在现有性能预算内的查询形态。
- 现在还是以后在投影之间共享每个修订的一次解析。
- 标题和空状态的准确措辞。
