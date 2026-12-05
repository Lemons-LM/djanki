# ADR 0011：投影注册表与解析器边界

状态：已接受（2026-11-29）

## 背景

`core` 拥有修订写入路径。有两个跨应用关注点会附加到每个新
修订上：

1. 投影应用需要根据 `properties` 槽位协调投影。
   `property.CategoryBinding` 目前就做这件事，未来的投影（搜索索引、
   链接表）也会遵循这一模式。
2. wikitext 解析需要一个引擎，但 `core` 不能依赖解析器的
   实现。

在本 ADR 之前，`create_revision()` 和 `restore_page()` 在**函数体
内部内联**导入了 `apps.property.services.categories.sync_category_bindings`，
以规避循环导入。这颠倒了依赖方向：领域核心依赖了
一个下游投影应用，而且这种耦合在模块层面不可见。`apps/core/services/parser.py` 是一个空的占位符，完全没有边界。

## 决策

- **投影注册表**（`apps/core/projections.py`）：投影应用在启动时按名称注册一个
  同步器（`AppConfig.ready()`）。注册表暴露
  `sync_projections(page, revision, properties)`，`create_revision()` 和
  `restore_page()` 调用它，而不是导入投影应用。注册会按名称替换，
  因此重新运行 `ready()`（测试覆盖时）是安全的。同步器失败会
  回滚修订。
- **解析器边界**（`apps/core/services/parser.py`）：core 定义
  `WikitextParser` 协议和 `ParsedWikitext` 结果（重定向目标、链接
  目标）。`apps.parser` 实现 `RegexWikitextParser`（重定向指令
  包括 `#重定向`、`[[link]]` 提取）并在启动时注册它。调用方
  调用 `parse_wikitext()`；没有注册解析器时会抛出
  `parser_not_configured`（500）。

## 后果

- `core` 不再在任何地方导入 `apps.property`；新的投影（搜索、链接
  表）无需在 `core` 服务内部做任何改动。
- 同一个接缝已为更丰富的解析器做好准备；引擎可以在一个协议背后
  替换。
- 注册发生在导入/启动时，因此清空注册表的测试
  必须恢复它（目前没有这样做；注册表在实践中是仅追加的）。
- 在安装 `apps.parser`（或其他解析器应用）之前，`parse_wikitext()` 会抛出异常；
  core 自己从不解析 wikitext。

## 被否决的方案

- **Django signals**（`Revision` 上的 `post_save`）：信号隐藏了写入路径，
  在服务的实务纪律之外运行，且无法原子地使修订失败。
  仓库约定已经声明信号不得写入领域状态。
- **通过 `apps` 应用注册表间接层直接导入**：仍然将 core 耦合到
  特定的应用模块路径。
- **将分类同步移入 core**：会把属性领域逻辑放到错误
  的应用中。

## 后续工作

- 当实现 `apps/search` 时，搜索索引投影在此注册。
- 更丰富的 `ParsedWikitext` 字段（wikitext 中的模板、嵌入、分类）
  扩展该 dataclass 而无需改变调用点。
