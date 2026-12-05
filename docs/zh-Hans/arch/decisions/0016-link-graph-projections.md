# ADR 0016：链接图投影与特殊页面

状态：已接受（2026-12-05）

## 背景

Djanki 没有关于哪些页面链接到哪些标题的投影。`TitleBinding`、
`CategoryBinding`、`FileUsageBinding` 和 `TemplateBinding` 各自覆盖一种
关系，而解析器过去只为 wikitext 提取 `[[...]]` 目标。
因此，依赖链接图的 MediaWiki 特殊页面——孤立
页面、需要的页面/分类/模板/文件、链入页面、最多链接页面
和相关更改——只能在请求时扫描每个当前修订来回答，
这与读路径规则矛盾。

Markdown 是原生内容语言（ADR 0015），因此链接提取也必须适用于
Markdown 页面，同时不将解析逻辑移出可替换的解析器
组件（ADR 0014）。

## 决策

- 添加两个由 `core` 在修订事务内写入的可重建投影：
  - `LinkBinding`（`source_page`，`kind` = `link`/`transclusion`，目标
    `namespace` + `normalized_title`，释放历史）；
  - `ExternalLinkBinding`（`source_page`，绝对 `http(s)` URL，释放
    历史）。
- 不存储目标页面外键。解析始终连接生效的 `TitleBinding`
  行，因此之后创建、移动或删除页面无需重写投影。
- 在同步服务中规范化目标，而不是在解析器事实中：剥离片段，
  剥离一个前导 `:`（这会强制主命名空间），将 `Image:` 别名
  映射为 `File`，然后对链接使用 `MAIN`、对
  嵌入使用 `TEMPLATE` 调用 `normalize_title`。
- 通过 `apps.core.projections` 注册同步，与文件使用和
  模板并列；删除时释放行，恢复时重新同步，并暴露
  `rebuild_link_bindings [--check]` 以及一个特殊页面动作。
- 添加 `markdown-parser` v1 契约（`POST /internal/v1/parse-markdown`），包含
  `link_targets`、`template_targets` 和绝对 `external_links`；在 Python 引擎和 Rust 服务中实现它。以增量方式向 parse-v1
  添加 `external_links`。
- 保留 `Page.redirect_target` 作为重定向报告的权威来源，并在 `create_page` 和 `edit_page` 中都使其与 `properties.redirect` 同步。
- 从一个声明式 `Listing` 注册表渲染特殊页面套件，使用一个
  通用视图、共享可见性过滤和可选的 `required_action`。
  链接派生的列表从不扫描页面文本。

## 后果

- 链接报告廉价且与修订事务一致。
- `sync_projections` 打开一个短生命周期的解析缓存，因此文件使用、模板
  和链接同步器每个 main 槽位共享一次解析。文件使用和模板
  绑定也根据内容模型分发（wikitext 使用 parse-v1，
  Markdown 使用 markdown-parser），而不是用 wikitext
  引擎扫描 Markdown。
- 未解析的引用会在页面之后被创建时隐式解析，因为
  解析是连接而非存储的状态。只有在历史漂移之后才需要重建。
- 封禁列表数据仅限于 `user.block_user`；其他列表使用与
  `visible_pages` 相同的已删除/已隐藏过滤器。
- 外部链接仅为绝对 `http(s)`；相对链接、片段、图片和
  `mailto:` 不被索引。超过 2,048 个字符或 UTF-8 字节的 URL 会被跳过，以便
  SQLite 和 PostgreSQL 行为一致，并保持 btree 索引有效。
- 迁移 0009 在部署时一次性回填投影（在空
  数据库上是无操作）。管理命令仍可用于修复：
  `manage.py rebuild_link_bindings [--check]`。
- 删除页面会运行注册的投影释放处理器；模板应用
  在那里移除其绑定，恢复时重新同步它们。

## 被否决的方案

- **每个请求扫描当前修订。** 没有 schema 变更，但每个视图上都是 O(页面数) 的解析，
  且无法廉价地分页。
- **存储解析后的 `target_page` 外键。** 在创建、移动和删除后会过时；
  每个标题生命周期事件都需要一次重新解析。
- **在仅 Python 的辅助函数中提取 Markdown 链接。** 破坏引擎中立的
  解析器契约；Rust 服务必须返回相同的事实。
- **保持封禁列表公开。** 封禁原因、签发者和 IP 是受限
  数据；`user.block_user` 是管理它们的现有权限。
- **每个特殊页面一个专门的视图。** 约 40 个页面会重复分页、
  可见性和权限逻辑。

## 后续工作

- 文件分类和 `未分类的文件`，这需要一个文件分类模型。
- Scribunto/Lua 和完整的 MediaWiki 对等性是推迟的未来目标。
- 全局/中央页面、OAuth 注册、2FA、小工具、TimedText、Lint 和
  跨 wiki 数据不是当前目标。
