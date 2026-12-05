# Template 应用

`apps.template.services.transclusion.expand_templates()` 为浏览器页面渲染器提供有界的
模板嵌入。模板名称在命名空间 10 中解析；支持位置/命名参数以及
`{{{name|default}}}` 参数。

展开有深度限制、避免循环，并省略无法解析或不可读的模板。这是有意为之的小型子集：
解析器函数、完整的嵌套参数解析以及 MediaWiki 的完整模板语义（尤其是 Scribunto/Lua）
均未实现；支持常见的解析器函数和魔术字子集。

`TemplateBinding` 是每个源页面所嵌入模板页面的可重建投影。新修订在修订事务中同步
绑定，wikitext 使用 parse-v1 事实，Markdown 使用 markdown-parser 事实；删除源页面
会移除其绑定，恢复则会重新同步。已注册的解析器使用这些绑定，通过嵌套嵌入施加生效中
的级联保护，最多追溯十个源页面跳。已删除/已隐藏的源页面和已过期的保护不参与计算。
使用以下命令重建或检查该投影：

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
- 魔术字 `PAGENAME`、`FULLPAGENAME`、`NAMESPACE`、`BASEPAGENAME`、
  `SUBPAGENAME`、`SITENAME`、`NUMBEROFPAGES`、`NUMBEROFFILES`，以及表示
  字面竖线的 `{{!}}`。

依赖页面的魔术字使用可选的 `context_title` 参数；Web UI 和 MediaWiki 的
`action=parse` 会传入页面标题。不支持的功能会展开为空字符串。
