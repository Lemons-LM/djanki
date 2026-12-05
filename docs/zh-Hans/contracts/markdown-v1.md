# Markdown 渲染器契约 v1

状态：当前。契约名称 `markdown-renderer`，版本 `1`。

Djanki 的原生内容语言是 Markdown（ADR 0015）。Wikitext 仍作为兼容内容模型，
并拥有自己的 [render-v1](render-v1.md) 契约。

## 请求

一个 Markdown 文档，外加可选的链接前缀和图片映射。模板和解析器函数由调用方
在渲染前展开。

## 响应

由 CommonMark 生成并经转义的 HTML，具有：

- 原始 HTML 被禁用（源码中的 `<script>` 会被转义），
- `[[Target|caption]]` wiki 链接（分类链接隐藏，文件链接/图片与
  render-v1 中相同），
- CJK 强调：`**粗体**` / `*斜体*` 可紧邻中文文本和标点使用，无需空格。

其余一切遵循 CommonMark（标题、列表、代码围栏、链接、强调、段落）。生成的
wiki 链接和图片 HTML 会被转义；渲染器从不会原样透传源码 HTML。

## 一致性测试套件

规范用例签入于
[`apps/parser/contracts/markdown-v1.json`](../../apps/parser/contracts/markdown-v1.json)。
Python 使用 `apps.parser.conformance`：

```python
from apps.parser.markdown import render_markdown
check_markdown_conformance(render_markdown)   # [] means pass
```

测试会用参考渲染器、一个夹具重放桩和一个故意写坏的渲染器来运行该套件。
目前有两个实现通过该夹具：Python 渲染器和 Rust 服务（`services/parser`，
`cargo test`）。Rust 服务以 `X-Djanki-Contract: markdown-renderer/1` 提供
`POST /internal/v1/render-markdown`；设置 `DJANKI_PARSER_SERVICE_URL` 后，
Django 远程适配器会使用它。

## 版本规则

在 v1 内新增字段是兼容的；改变转义、链接语义或 CJK 强调规则需要新的夹具版本。
