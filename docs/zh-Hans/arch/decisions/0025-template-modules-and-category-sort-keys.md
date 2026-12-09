# 0025 — 模板模块与分类排序键

- 状态：已接受
- 日期：2026-12-09

## 背景

模板与分类子系统可用，但缺少编辑器习以为常的能力：嵌入忽略
`<noinclude>`/`<includeonly>`/`<onlyinclude>`；参数默认值不能引用其它参数；没有
`Module:` 命名空间和 `{{#invoke:}}`；缺少 `#ifexpr`、`#iferror`、`#titleparts`、
`#time`；分类没有排序键，列表实际按绑定 id 排序；隐藏分类
（`__HIDDENCAT__`）未被识别。

架构要求 properties 仍是分类成员关系的唯一写入来源（ADR 0010/0022），设计必须保留
这一约束与修订同步投影。

## 决定

1. **include 指令。** 模板正文先去注释；存在 `<onlyinclude>` 时只嵌入这些块，否则
   移除 `<noinclude>` 并解包 `<includeonly>`。源修订不变。
2. **嵌套参数默认值。** 参数替换递归解析默认值，支持
   `{{{1|{{{2|fallback}}}}}}`。
3. **更多解析器函数。** 支持 `#ifexpr`、`#iferror`、`#titleparts`、`#time`、
   `DEFAULTSORT`、`DISPLAYTITLE`。
4. **Module 命名空间与 Lua。** 内置 `Module`（828）与 `Module talk`（829），首字母
   大小写不敏感；模块页使用普通修订模型，主槽保存 Lua 源码。
5. **`#invoke` 运行时。** 每次页面展开惰性创建一个 `lupa` 运行时并复用。模块可用
   Scribunto 子集：`frame.args`、`frame:getParent()`、`frame:getTitle()`、
   `frame:expandTemplate`、`frame:callParserFunction`，以及 `mw.text`、
   `mw.ustring`、`mw.title`、`mw.site`、`mw.log`。模块返回值按 wikitext 再次解析。
6. **沙箱与限制。** 移除 `io`、`os`、`package`、`debug`、`require`、`dofile`、
   `loadfile`、`load`、`loadstring`、`collectgarbage`、`coroutine`、`arg`；内存上限 64 MiB；
   五百万条指令后中止。任何 Lua/Python 错误记录日志并渲染为空。
7. **可选依赖。** `lupa` 属于 `lua` extra 与 dev 依赖。未安装时 `#invoke` 渲染为空，
   `manage.py check` 报告 `template.W001`。
8. **模块依赖。** `TemplateBinding` 同时记录 `#invoke` 目标，使重建检查与级联保护
   覆盖模块页。
9. **分类排序键。** `properties.categories` 接受字符串与 `{title, sort_key}` 对象；
   可选的 `properties.default_sort_key` 提供页面级键。有效键依次为显式键 → 默认键 →
   成员主标题。`CategoryBinding.sort_key` 保存有效键以便 SQL 排序；旧行由选择器回退。
10. **隐藏分类。** 分类页当前主槽包含 `__HIDDENCAT__` 时，成员页分类栏省略它，
    分类页显示提示，属性编辑器仍可见。
11. **API 对等。** REST 成员/历史行暴露 `sort_key`；MediaWiki `prop=categories`
    行包含有效 `sortkey`。

## 后果

- 模板与分类行为贴近常见 MediaWiki 编辑模型，且没有引入第二个分类事实来源。
- Lua 模块是受信代码。沙箱约束 bug，不构成对拥有模块编辑权者的安全边界。
- 默认安装不执行 `#invoke`；需要模块的部署应安装 `lua` extra，检查警告使其可见。
- 排序键被反规范化到绑定；标题变化通过正常修订/投影路径重新推导。旧行在重建前也能
  正确排序，但应重建以刷新存储值。
- `mw.ustring` 的大小写与长度按 Unicode 实现，模式匹配回退到按字节的 `string` 库。

## 被否决的方案

- **用 Python 实现 Lua。** 部分解释器更慢、兼容性更差，且仍需沙箱。
- **为模块新增内容模型/解析服务。** 模块源码很小且在渲染路径读取，新增内容模型和迁移
  只会增加复杂度。
- **只把排序键存进 properties 并在 Python 中排序。** 分页与 SQL 排序会不一致，大分类
  需要加载全部行。
- **由 wikitext 分类链接驱动成员关系。** 会造成第二个写入来源，破坏属性编辑器与投影
  保证（ADR 0022）。

## 后续工作

- 其余 Scribunto 库（`mw.html`、`mw.language`、完整 `mw.site.stats`）与逐次渲染的
  CPU 预算。
- 脚本错误与模板循环的跟踪分类。
- 在 `Special:Categories` 标记隐藏分类。
