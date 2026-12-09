# Template 应用

`apps.template.services.transclusion.expand_templates()` 为浏览器页面渲染器提供有界的
模板嵌入。模板名称在命名空间 10 中解析；支持位置/命名参数以及
`{{{name|default}}}` 参数，默认值可以引用其它参数（`{{{1|{{{2|fallback}}}}}}`）。

展开有深度限制、避免循环，并省略无法解析或不可读的模板。展开前会移除 HTML 注释；
被嵌入的模板正文遵循 `<noinclude>`、`<includeonly>` 与 `<onlyinclude>`：存在
onlyinclude 块时只嵌入这些块的内容。源修订永远不会被修改。

## Lua 模块

`Module:`（828）与 `Module talk:`（829）是内置命名空间。模块页在主槽保存 Lua 源码，
通过以下语法调用：

```wikitext
{{#invoke:Module name|function|positional|name=value}}
```

`apps.template.services.lua.LuaModuleRuntime` 通过可选的 `lupa` 依赖（`uv sync --extra
lua`）嵌入 Lua。一次页面展开中的所有模块共用一个运行时。模块可用的 Scribunto 子集：

- `frame.args`（位置参数同时支持 `frame.args[1]` 与 `frame.args["1"]`；缺失键返回 `""`）
- `frame:getParent()`、`frame:getTitle()`
- `frame:expandTemplate{title=..., args={...}}`
- `frame:callParserFunction{name=..., args={...}}` 与
  `frame:callParserFunction(name, {args...})`
- `mw.text`（`trim`、`lower`、`upper`、`len`、`sub`、`ucfirst`、`lcfirst`、`split`）
- `mw.ustring`（`len`、`sub`、`lower`、`upper`，按 Unicode 语义）
- `mw.title.new`，含 `text`、`prefixedText`、`fullText`、`namespace`、`nsText`、
  `exists`、`id`、`isRedirect`、`getContent()`
- `mw.site.siteName`、`mw.log`、`mw.logObject`

模块返回值会作为 wikitext 再次解析，因此模块可以返回模板调用。

沙箱移除 `io`、`os`、`package`、`debug`、`require`、`dofile`、`loadfile`、`load`、
`loadstring`、`collectgarbage`、`coroutine` 与 `arg`，内存上限 64 MiB，并在五百万条指令后中止
模块。任何 Lua/Python 错误都会记录日志并渲染为空文本。未安装 `lupa` 时 `#invoke`
同样渲染为空，`manage.py check` 报告 `template.W001`；安装该 extra 即可启用。

模块是受信代码：沙箱用于约束 bug 而非恶意编辑者，因此只应把 Module 命名空间的编辑权
授予可信用户。

参见 [ADR 0025](../../arch/decisions/0025-template-modules-and-category-sort-keys.md)。

## 模板绑定

`TemplateBinding` 是每个源页面所嵌入模板**与模块**页面的可重建投影。新修订在修订事务
中同步绑定，wikitext 使用 parse-v1 事实，Markdown 使用 markdown-parser 事实，并额外
扫描 `{{#invoke:...}}` 目标；删除源页面会移除其绑定，恢复则会重新同步。已注册的解析器
使用这些绑定，通过嵌套嵌入施加生效中的级联保护，最多追溯十个源页面跳。已删除/已隐藏
的源页面和已过期的保护不参与计算。使用以下命令重建或检查该投影：

```bash
uv run python manage.py rebuild_template_bindings
uv run python manage.py rebuild_template_bindings --check
```

核心拥有投影注册表和级联解析器注册表。template 应用在 `AppConfig.ready()` 中注册
二者，以避免 core 到 template 的导入依赖。

```bash
uv run pytest apps/template/tests.py apps/parser/tests.py -q
```

## 解析器函数与魔术字

`expand_templates` 会先求值常见解析器函数，再回退到页面嵌入：

- `#if`、`#ifeq`、`#switch`、`#expr`（数值运算）、`#ifexist`
- `#ifexpr`、`#iferror`、`#titleparts`、`#time`（常用单字母格式码）
- `DEFAULTSORT` 与 `DISPLAYTITLE` 展开为空文本；分类排序键来自 properties 槽
- 魔术字 `PAGENAME`、`FULLPAGENAME`、`NAMESPACE`、`BASEPAGENAME`、
  `SUBPAGENAME`、`SITENAME`、`NUMBEROFPAGES`、`NUMBEROFFILES`、`CURRENTYEAR`、
  `CURRENTMONTH`、`CURRENTMONTHNAME`、`CURRENTDAY`、`CURRENTTIME`，以及表示
  字面竖线的 `{{!}}`。

依赖页面的魔术字使用可选的 `context_title` 参数；Web UI 和 MediaWiki 的
`action=parse` 会传入页面标题。不支持的功能会展开为空字符串。
