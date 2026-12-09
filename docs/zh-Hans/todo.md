# Djanki TODO

状态截至 2026-12-05（已对照代码与测试审计）。最初的 P0/P1 缺陷清单已解决，或被核心重构取代。当前发布范围已完成；本文档记录已完成的工作、推迟的未来目标，以及仍未排期的小型后续事项。开发指南见 [development](development/index.md)。

## 已完成

- 用户与用户权限模块（2026-12-06）：类型化 `UserPreferences`（资料、语言/时区、邮件、
  最近更改与监视列表默认值）；带过期与 `sync_user_rights` 的 `GroupGrant` 历史；
  `Special:UserRights`、`Special:GroupRights`、`Special:Block`、`Special:Unblock`；
  自动确认晋升；修改/重置密码、邮件确认与用户间邮件；贡献/资料页；修订巡查与自动
  巡查；最近更改筛选、字节变化、差异/历史/作者链接、监视强调与 RSS；REST 以及
  `meta=userinfo`、`action=options/userrights/block/unblock/patrol`、
  `list=usercontribs/blocks` 兼容。参见
  [ADR 0018](arch/decisions/0018-user-preferences-grants-and-patrol.md) 与
  [功能调研](arch/mw-feature-survey.md)。
- 统一的 `Revision` + `Content` + `RevisionSlot`；一次修订就是一个完整快照。
- 全局数字 revid，外加可读的 `p{page_id}-r{number}` slug。
- 页面创建/编辑/移动/删除/恢复/保护/隐藏服务，带事务和 `base_revid` 冲突检测。
- 标题作为属性，包含主标题/别名，以及保留释放历史的 `TitleBinding`。
- 从 `properties.categories` 投影出的分类绑定，带释放历史和重建命令。
- 结构化 `PageProtection` + 仅追加的 `ProtectionLog`。
- 仅追加的 `Block` 历史，含到期时间、封禁/解封服务与 API。
- 从用户最后使用的 IP 派生的自动封禁；关联的软 IP 封禁拒绝写入但允许读取，并随其来源用户封禁一并解除。
- 核心变更服务统一使用 `WriteResult[T]` 成功信封。
- 按模型划分的权限、`post_migrate` 用户组播种、对象级 `can()`/`require()`。
- DRF `/api/v1/`、OpenAPI、错误信封、匿名读取策略。
- SQLite 测试矩阵、PostgreSQL CI 任务、pre-commit、mypy/django-stubs、LICENSE。
- 英文的架构、应用、API、路由与开发文档。
- 投影注册表（`apps/core.projections`）：`core` 不再导入 `apps.property`；投影在启动时注册（ADR 0011）。
- 解析器边界：core 中的 `WikitextParser` 协议 + `parse_wikitext()`，`apps/parser` 中的 `RegexWikitextParser` 引擎（ADR 0011）。
- `gc_content` 管理命令删除无引用的 `Content` 行并报告回收的字节数。
- 分类成员/历史选择器和 `/api/v1/categories/{members,bindings}/` 端点。
- 分类页面的移动和交换会在修订中更新成员属性，并以原子方式保留分类绑定的释放历史。
- 保护服务拆分为 `services/protection.py`；`edit_conflict()` 统一冲突负载；共享的 `common/utils.actor_name` 和 `common/admin` 只读基类。
- IP/网段封禁（ADR 0012）：`Block` 可作用于用户、IP 或 CIDR 网段；`BlockedIpMiddleware` 拒绝来自被封禁地址的匿名流量；多态的 `/api/v1/blocks/` 端点。
- 修订比较：`GET /api/v1/revisions/{lookup}/diff/` 提供统一文本 diff 和语义属性 diff；`GET /api/v1/namespaces/` 暴露命名空间注册表。
- 分页的 `/api/v1/recent-changes/` 信息流，提供最新的可见页面修订。
- 修订 API 元数据包含父修订、小编辑/机器人标志、主槽位大小和 SHA-1；提供槽位级 diff 和修订比较。
- `/api.php` 兼容适配器支持将 `query`、`edit` 和 `move` 以薄转换方式映射到核心服务。
- 修订支持额外的命名槽位角色和内容模型标识符，而无需改动 `Revision` 模型；未变更的扩展槽位在编辑时原样延续。
- 可配置的命名空间注册表：可通过 `DJANKI_NAMESPACES` 扩展或覆盖内置命名空间；标题解析、大小写规则和命名空间 API 使用配置中的定义。
- 测试工厂（`tests/factories.py`）、针对热点读路径的查询次数回归测试、CI 中 85% 的 pytest-cov。
- 生产环境加固：DRF 限流（匿名 60 次/分钟，用户 240 次/分钟），以及生产设置中从环境变量读取的 `CSRF_TRUSTED_ORIGINS`。
- 静态/媒体设置、生产 JSON 日志和代理 SSL 头配置。
- 初始的 `/wiki/{title}` 渲染，带读取权限检查，以及永久性的别名/重定向规范化。
- 在 `/edit/{title}` 提供服务端渲染的主槽位编辑，带服务级权限、乐观修订检查，以及冲突草稿保留。
- 有界的模板嵌入，支持位置/命名参数和循环保护，并与解析器目标提取和浏览器渲染集成。
- 模板嵌入绑定和有界级联保护，随修订同步，并可通过 `rebuild_template_bindings` 重建。
- 同步的、具名扩展钩子，以及统一的操作日志，在 `/api/v1/operations/` 提供目标/时间筛选。
- 英文/简体中文的 locale 协商和 gettext 目录工作流，含已翻译的操作历史标签和 API 消息。
- 与修订同步的当前页面搜索，带重建/检查命令，以及分页的、感知读取权限的查询端点。
- 基于存储的文件上传与下载，带不可变的文件修订元数据、乐观替换冲突和文件移动事件。
- 哈希存储、可过期/可吊销的机器人密码，以及 OAuth2 bearer token 内省，带生产 HTTPS 配置和本地权限校验。
- 标题排序/限制：标题字符数和 UTF-8 字节数限制分别文档化并测试，命名空间的大小写规则亦然。
- 从重置后 schema 出发的首个发布迁移计划记录在 `docs/development/migrations.md`。
- 生产环境 `DJANGO_SECRET_KEY` 的存储与协同轮换指南。
- `webui`、`parser`、`search`、`special` 和 `extension` 应用的范围文档。
- 解析器契约 v1（`docs/contracts/parse-v1.md`）：引擎中立的 JSON fixture（`apps/parser/contracts/parse-v1.json`）、`apps.parser.conformance` 适配器，以及证明桩实现可通过而有缺陷实现失败的一组测试。
- 搜索契约 v1（`docs/contracts/search-v1.md`）：索引/查询结构和匹配语义固定于 `apps/search/contracts/search-v1.json`，`apps.search.conformance` 套件，`DatabaseSearchBackend` 参考适配器，以及一个独立的、证明引擎中立性的内存实现。
- 内部解析端点：`POST /internal/v1/parse` 返回 parse-v1 结构，不纳入 OpenAPI，由共享的 `DJANKI_INTERNAL_TOKEN` 门控，未设置 token 时该端点不存在。
- 内部搜索端点：`GET /internal/v1/search` 返回 search-v1 命中，遵循调用者或匿名的读取权限，拒绝未知操作者，并共享相同的 token 门控和 OpenAPI 排除规则。
- Wikitext 渲染 v1（`docs/contracts/render-v1.md`）：标题、内部链接、列表和强调渲染为转义后的 HTML，带规范用例，`/wiki/` 页面改用渲染器而不是显示源码标记。
- 事务性发件箱（`docs/contracts/events-v1.md`）：`revision.created`、`revision.deleted` 和 `revision.restored` 在写事务中写入；`relay_outbox` 至少投递一次，记录失败以供重试，并标记已投递的事件。
- 浏览器导航：修订历史、修订永久链接、`?oldid=` 链接、最近更改、搜索和首页（Main Page 重定向或页面索引），并提供渲染页面中的链接与已隐藏修订过滤。
- 搜索排序：标题匹配排在正文/属性匹配之前，每一层内部按从新到旧排序；search-v1 契约仍不规定顺序。
- MediaWiki `action=query&prop=revisions`：`rvlimit`/`rvprop` 选择修订字段（id、时间戳、用户、注释、大小、标志、内容），按从新到旧排序，已隐藏修订对读者隐藏，未知 prop 被拒绝。
- MediaWiki `action=query&list=allpages|search`：按字母顺序的活跃标题，带 `aplimit`，以及搜索服务的命中，带 `srsearch`/`srlimit`；未知的 list 模块和缺失的搜索词是显式校验错误。
- MediaWiki `action=parse`：通过解析器和渲染器边界渲染当前修订，在读取权限下返回 MediaWiki 的 `text.*` 结构。
- MediaWiki `prop=categories|links`：分类行来自属性槽位，去重后的链接行来自解析器事实，命名空间前缀已解析。
- 解析器事实以附加方式扩展了 `sections`（标题文本）和 `categories`（分类链接目标），由新的 parse-v1 一致性用例覆盖并通过 `/internal/v1/parse` 暴露。
- MediaWiki `list=recentchanges`：按从新到旧排序的编辑行，含修订、页面、用户、时间戳、注释和标志字段，遵循可见性与 `rclimit`。
- MediaWiki `list=prefixsearch`：在活跃主绑定上做规范化标题前缀匹配，结果含命名空间、标题和页面 id。
- 渲染器支持嵌套列表和 `[https://…]` 外部链接（仅 http/https，`rel=nofollow`，标签已转义），并新增 render-v1 一致性用例。
- MediaWiki `list=logevents`：操作日志条目以 `letype`/`lelimit` 映射到日志类型/动作，对没有删除审查权限的调用者隐藏删除日志。
- MediaWiki 对 `allpages`、`prefixsearch`、`search`、`recentchanges` 和 `logevents` 的续页，带模块 token 和通用 `continue` 标记。
- MediaWiki `action=delete`/`undelete`：仅 POST 的软删除和恢复，经由核心生命周期服务，undelete 通过标题绑定历史解析。
- MediaWiki `action=protect`：将 MediaWiki 的保护对和到期时间解析进结构化保护服务，并提供显式校验错误。
- MediaWiki `action=upload`：仅 POST 的 multipart 上传，经由文件服务，带 `filename`/`comment`，并显式拒绝缺失文件。
- 解析器 `images` 事实和 MediaWiki `prop=images`：唯一的文件链接被规范化为 File 命名空间标题，并附加 parse-v1 一致性覆盖。
- 渲染器表格：`{| ... |}` 行、表头/数据单元格、标题和行内标记，并新增 render-v1 一致性用例。
- MediaWiki `list=allimages`：活跃文件记录，带下载 URL、`ailimit`、`aifrom` 和标题键续页。
- 渲染器链接语义：分类链接隐藏，仅含分类的段落省略，文件/图片链接变为 File 页面链接，并新增一致性用例。
- MediaWiki `prop=imageinfo`：File 命名空间元数据（URL、大小、sha1、mime、时间戳、用户），对不存在的文件带 `missing` 标记。
- Web UI 文件描述页：`/wiki/File:{name}` 渲染已存储的元数据和下载链接，使渲染出的文件链接可访问。
- Web UI 修订 diff：`?diff=prev&oldid=` 和 `?diff=N&oldid=M` 渲染统一的主槽位 diff，带页面、隐藏和父修订检查。
- 渲染器定义列表：`;`/`:` 行变为 `dl`/`dt`/`dd`，包括同一行的 `; term : definition` 形式。
- MediaWiki `prop=info&inprop=url|protection`：页面/编辑 URL 和活跃保护行，对未知 inprop 显式校验。
- Rust parse-v1 服务（`services/parser`）：在 `cargo test` 下通过签入的一致性 fixture，服务 `/internal/v1/parse`，Django 通过 `DJANKI_PARSER_SERVICE_URL` 并带契约版本检查切换到它。
- 文件使用投影：`FileUsageBinding` 按当前修订跟踪解析出的文件链接，带释放历史、删除/恢复处理、`rebuild_file_usage` 和 MediaWiki `prop=fileusage`。
- Rust render-v1：服务提供 `/internal/v1/render` 并通过签入的 render-v1 fixture；Django 远程适配器通过它渲染。
- Rust markdown-v1：服务提供 `/internal/v1/render-markdown`，通过 markdown-v1 fixture，远程适配器在配置后使用它。
- Rust search-v1：`services/search` 通过签入的 fixture，提供内部查询/索引路由，由发件箱 sink 喂入，通过仅追加日志持久化，并支持 `push_search_index`。
- 渲染器图片映射：在 Web UI 中，链接的上传文件通过调用方提供的文件名到 URL 映射渲染为 `<img>`，Python 和 Rust 渲染器均支持。
- 表格 class：两个渲染器都会保留（转义）表格行和单元格行上的 `class="..."`，并新增 render-v1 用例。
- 监视列表：`user.Watch`、监视服务、REST 与 MediaWiki 端点、Web UI 开关和 `/watchlist/`。
- 模板解析器函数和魔术字：`#if`、`#ifeq`、`#switch`、`#expr`、`#ifexist`、页面/站点魔术字，并接入页面上下文。
- 渲染器嵌套表格和 `class`/`id` 表格属性，并带一致性用例。
- 从缺失标题创建页面（默认 Markdown）、分类成员页面、分页 Web 搜索和文件上传表单。
- 原生 Markdown 内容语言（ADR 0015）：`markdown` 是默认内容模型，`markdown-v1` 契约和 CJK 安全的强调语法，Web UI/action=parse 按内容模型分派，MediaWiki 编辑仅限 wikitext 页面。
- MediaWiki `meta=siteinfo|userinfo`、`list=allusers|allcategories`，以及两个渲染器中的图片缩略图（`thumb`、`NNpx`、说明文字）。
- 契约一致性是显式的 CI 步骤（`parser`、`search`、`outbox` 套件），`docs/common/index.md` 现在记录了真实的 `common/` 辅助工具和有意的 `infrastructure/` 占位。
- 模板模块与分类排序键（2026-12-09）：include 指令
  （`<noinclude>`/`<includeonly>`/`<onlyinclude>`）、嵌套参数默认值、
  `#ifexpr`/`#iferror`/`#titleparts`/`#time`、内置 `Module:` 命名空间、沙箱化的
  Lua `#invoke` 运行时（可选 `lupa` extra）、模块依赖绑定与级联保护、分类排序键/
  默认排序键，以及隐藏分类（`__HIDDENCAT__`）。参见
  [ADR 0025](arch/decisions/0025-template-modules-and-category-sort-keys.md)。

## 未来目标（推迟）

当前发布范围已完成。以下为未来目标，属于推迟项或以待测量为门槛；它们不是对当前发布的承诺：

- **其余 Scribunto 库**（`mw.html`、`mw.language`、完整 `mw.site.stats`）与逐次渲染的 CPU 预算，以及完整的 MediaWiki 解析器对等。已记录的子集与已签入语法是完整的。
- **跟踪分类**（脚本错误与模板循环）；显式隐藏分类已实现。
- **超出已记录子集的完整 MediaWiki action-API 对等**。适配器目前实现 [API 文档](apps/api/index.md) 中列出的模块；扩展它是未来目标。
- **非 class/id 的表格属性**和非数字图片尺寸。
- **文件分类**（`未分类的文件`）。
- **Go 读取/网关层。**一个未来目标，待性能剖析表明源站读取 QPS 或框架 CPU 足以证明其必要时再评估（ADR 0014）。
- **核心实现语言重写。**长期未来目标，未排期。

## 非当前目标

- **全局/中心特殊页面**（全局账户、封禁与用户组、OAuth 注册、2FA、小工具、TimedText、Lint、跨 wiki 数据）。这些需要 Djanki 并不具备的子系统，目前不是目标。

## 跟踪中的后续事项

小型的、未排期的后续事项。它们记录在应用文档/ADR 中，不阻碍上述功能完成状态：

- 限流式软性（仅编辑）IP 封禁（ADR 0012）。
- 保护到期通知，以及专用的保护日志搜索/特殊页面（ADR 0009；级联保护已实现）。

## 历史说明

重构前的审计发现了循环的非空页面外键、三处标题真相来源、损坏的标题同步信号、拆分的修订 ID、在 `Permission` 创建之前播种权限、非原子写入，以及损坏的分类时间戳。这些问题已通过模型重置和 ADR 中描述的服务解决。
