# 模板（含模块）与分类系统完善设计

- Date: 2026-12-09
- Status: approved for implementation
- Related: `docs/apps/template/index.md`, `docs/apps/property/index.md`,
  `docs/arch/mw-feature-survey.md`, ADR 0014, ADR 0025

## 1. 意图

Djanki 的模板与分类已具备可用基础：有界嵌入、常用解析器函数和魔法字、
`TemplateBinding` 投影、`CategoryBinding` 投影、分类页与属性编辑器。但与
MediaWiki 语义仍有明确缺口（见 `mw-feature-survey.md` 的 Partial 标注）：

1. 模板没有 `<noinclude>` / `<includeonly>` / `<onlyinclude>`，模板文档会混入正文。
2. 模板参数默认值不能嵌套引用其它参数。
3. 没有 Lua 模块（`Module:` 命名空间与 `{{#invoke:}}`），模板逻辑只能用解析器函数拼。
4. 缺少 `#ifexpr`、`#iferror`、`#titleparts`、`#time` 等常用解析器函数。
5. 分类没有排序键（`[[Category:X|Key]]` / `DEFAULTSORT`），成员顺序实际按主键。
6. 没有隐藏分类（`__HIDDENCAT__`）。

本设计在**不破坏 properties 作为分类唯一真源**、不改变既有契约的前提下补齐这些
能力。Lua 运行时通过可选依赖 `lupa` 提供；未安装时 `#invoke` 输出空串并记录
脚本错误分类，站点其余功能不受影响。

## 2. 目标

1. 模板嵌入遵循 MediaWiki 的 include 指令与注释剥离规则。
2. 模板参数支持嵌套默认值。
3. `Module:`（828）与 `Module talk:`（829）命名空间；`{{#invoke:Module|fn|...}}`
   在受限 Lua 沙箱中执行，支持 `frame.args`、`frame:getParent()`、
   `frame:expandTemplate`、`frame:callParserFunction` 与 `mw.text` / `mw.ustring` /
   `mw.title` / `mw.site` / `mw.log` 的核心子集。
4. 模块页被 `TemplateBinding` 追踪，级联保护通过 `#invoke` 依赖生效。
5. 分类排序键：显式 `sort_key` > `properties.default_sort_key` > 成员页标题。
6. 隐藏分类：分类页正文含 `__HIDDENCAT__` 时，页面底部分类栏不显示该分类，
   分类页显示提示；属性编辑器仍可见可移除。
7. 属性编辑器、REST API、MediaWiki `prop=categories` 暴露排序键。
8. 所有新 UI 文本走 `{% ui %}` / `gettext_lazy`，补齐 zh_Hans。

## 3. 非目标

- Scribunto 的完整 Lua 库（`mw.html`、`mw.language`、`mw.site.stats` 全量、
  `mw.smw` 等）与逐指令 CPU 配额。仅提供文档化的核心子集，模块作者须为受信用户。
- 完整 MediaWiki 解析器语法（表格、魔术链接等）不变。
- 分类的跟踪分类（tracking categories）自动化：本轮只实现显式隐藏分类，
  跟踪分类仍为未来目标。
- 让 wikitext 正文中的 `[[Category:X]]` 反向写入 properties。properties 仍是
  分类成员关系的唯一写入来源；正文分类链接继续由解析器隐藏渲染。

## 4. 模板引擎

### 4.1 Include 指令

在把模板正文交给参数替换之前：

1. 若正文包含一个或多个 `<onlyinclude>`，只保留这些片段的内容（可嵌套，取最外层）。
2. 否则移除 `<noinclude>...</noinclude>` 片段。
3. 移除 `<includeonly>...</includeonly>` 标签本身，保留内部内容。

指令不区分大小写；未闭合标签按普通文本保留。剥离在每次**模板展开**时执行，
不修改源修订。

### 4.2 参数与注释

- 展开前移除 HTML 注释 `<!-- ... -->`（未闭合注释吞掉其余文本，与 MediaWiki 一致）。
- 参数替换递归解析默认值：`{{{1|{{{2|fallback}}}}}}` 先解析外层默认值中的参数，
  再带入当前帧的参数表；最多 10 层，超出按空串。
- 命名参数在首个顶层 `=` 处分割；位置参数从 1 开始，跳过显式命名的编号。

### 4.3 解析器函数

在现有 `#if` / `#ifeq` / `#switch` / `#expr` / `#ifexist` 基础上增加：

| 函数 | 语义 |
| --- | --- |
| `#ifexpr:expr\|then\|else` | 用安全算术求值，非零为真 |
| `#iferror:value\|then\|else` | 值包含 `<strong class="error">` 或求值失败时为真 |
| `#titleparts:title\|n\|first` | 按 `/` 切分标题并选取片段 |
| `#time:format\|now\|offset` | 支持常用日期格式码，默认 UTC |

`{{DEFAULTSORT:key}}` 与 `{{DISPLAYTITLE:title}}` 展开为空串（不影响正文），
排序键通过 properties 提供。

### 4.4 Lua 模块

- 命名空间：`MODULE = 828`、`MODULE_TALK = 829`，首字母大小写不敏感。
- 模块页使用现有 `wikitext` 内容模型保存 Lua 源码；读取主槽文本。
- `{{#invoke:Name|function|a|k=v}}`：
  1. 解析标题 `Module:Name`，检查读权限与循环（模块页 id 进入展开栈）。
  2. 每个 `expand_templates` 调用惰性创建一个 `LuaRuntime`，同一模块只加载一次。
  3. `function` 必须存在且可调用；返回 `nil` 时输出空串，其余按 Lua `tostring`
     转字符串。
- 参数值先经过本引擎展开；`frame.args` 是大小写敏感、缺失键返回空串的表。
- 沙箱：删除 `io`、`os`、`package`、`debug`、`require`、`dofile`、`loadfile`、
  `load`、`collectgarbage`；`set_max_memory(64 MiB)`；不设置 `arg`；捕获所有
  Python/Lua 异常并返回空串；输出受 `MAX_EXPANDED_CHARS` 约束。
- 兼容层：`unpack = table.unpack`，`mw.ustring` 的 `len`/`sub`/`upper`/`lower`
  使用 Python Unicode 实现，模式匹配函数回退到 Lua `string`。

## 5. 分类系统

### 5.1 属性形状

`properties.categories` 接受两种条目：

```json
["Category:People", {"title": "Category:Stubs", "sort_key": "A"}]
```

`properties.default_sort_key` 为可选字符串（默认 `""`）。字符串条目等价于
`{"title": ..., "sort_key": ""}`。校验只接受 Category 命名空间、非空标题、
`sort_key` 为长度 ≤ 255 的字符串。

### 5.2 投影

`CategoryBinding` 增加 `sort_key`（`CharField(max_length=255, blank=True)`）。
`sync_category_bindings` 以 `(display_title, sort_key)` 判断是否需要重建行；
变更时释放旧行并新建，保持不可变历史。`rebuild_category_bindings` 同步比较。

有效排序键在查询时计算：`NULLIF(sort_key, '')`，否则
`COALESCE(default_sort_key, 成员页主标题)`。`category_members` 通过
`Subquery` 取成员页当前主标题并 `Lower(Coalesce(...))` 排序；同键按页 id。

### 5.3 隐藏分类

`hidden_category_keys(keys)` 批量读取分类页当前主槽正文，检测
`__HIDDENCAT__`（大小写不敏感）。页面底部分类栏过滤隐藏分类；分类页显示
“隐藏分类”提示。属性编辑器和 API 不隐藏数据。

### 5.4 API 与浏览器

- `CategoryMemberSerializer` 增加 `sort_key`。
- MediaWiki `prop=categories` 行增加 `sortkey`（有效键）。
- 属性编辑器分类行增加“排序键”输入；空值写入字符串条目或省略 `sort_key`，
  以保持既有 JSON 形状稳定。
- 上传表单保持纯标题列表。

## 6. 失败模式与边界

| 场景 | 行为 |
| --- | --- |
| 未安装 `lupa` | `#invoke` 输出空串；`manage.py check` 提示可选依赖缺失 |
| 模块语法错误 / 运行时错误 | 输出空串，记录 `apps.template` 日志 |
| 模块死循环 | 受展开预算与 Lua 内存上限约束；不阻塞请求 |
| `{{{1}}}` 无值且无默认 | 空串 |
| 分类条目格式错误 | `InvalidTitle` / `ContentValidationError`，写事务回滚 |
| 隐藏分类检测页缺失 | 视为非隐藏 |

## 7. 兼容性

- 既有字符串分类条目、既有修订与绑定继续有效；迁移只新增可空默认字段。
- `rebuild_template_bindings --check` 的期望集合纳入模块页。
- 解析器契约（parse-v1）不变：模块目标由模板应用自己的扫描器提取。
- 不新增必装运行时依赖：`lupa` 放入 `[project.optional-dependencies] lua`
  并加入 dev 依赖，CI 覆盖。
