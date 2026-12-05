# ADR 0015：Markdown 作为原生内容语言

状态：已接受（2026-12-05）

## 背景

Djanki 是 MediaWiki 的重写，因此到目前为止 wikitext 是唯一实现的 main 槽位内容模型。
产品方向有所不同：原生创作使用
**Markdown 超集**（CommonMark 加上 wiki 链接、模板和解析器函数），
而 wikitext 存在是为了 MediaWiki 兼容性——导入、`api.php` 适配器
以及显式选择加入它的页面。

继续将 wikitext 视为默认会让每个新页面继承
MediaWiki 语法并迫使 Markdown 穿过兼容层，这与
预期的产品方向相反。

## 决策

- 添加 `ContentModel.MARKDOWN`（`markdown`），并使其成为
  `create_page` 和 `POST /api/v1/pages/` 的默认值。
- 原生 Markdown 是 CommonMark，具备：
  - 禁用原始 HTML（源 HTML 被转义），
  - wiki 链接 `[[Target|caption]]`，包括文件/分类语义，
  - 模板展开和解析器函数（`#if`、`#ifeq`、`#switch`、`#expr`、
    `#ifexist`）以及常见魔法字，
  - CJK 安全的强调：`**粗体**` 和 `*斜体*` 在中文文本和
    标点旁工作，无需空格；实现方式是在 CommonMark 之前提取 CJK 强调
    片段，并重新插入转义后的生成 HTML。
- 保留 `wikitext` 内容模型以保持 MediaWiki 兼容性。渲染和
  编辑根据槽位的内容模型进行分发：
  - Web UI 和 `action=parse` 对 `markdown` 渲染 Markdown，对
    `wikitext` 渲染 wikitext。
  - MediaWiki `action=edit` 拒绝非 wikitext 页面，而不是静默地将
    wikitext 写入 Markdown 页面。
- 现有页面保留其当前内容模型；没有批量重写。
- 在 `render-v1` 之外添加 `markdown-v1` 契约和一致性测试夹具。
  Markdown 渲染有一个 Python 参考实现和一个 Rust
  实现（位于解析器服务的 `/internal/v1/render-markdown`），两者
  都通过 `markdown-v1` 夹具。

## 后果

- 新页面是 Markdown，除非调用方显式请求其他文本模型。
- 编辑器仍然是纯 textarea；语法高亮不在范围内。
- 模板页面也是 Markdown；模板展开在
  Markdown 渲染之前替换参数，因此解析器函数在两种语言中都能工作。
- 搜索、段落编辑和投影操作于槽位文本，不依赖
  内容语言。
- MediaWiki 适配器按设计仍然是一个 wikitext 孤岛；混合语言的 wiki
  是按页面显式的，而非隐式的。

## 被否决的方案

- **保持仅 wikitext。** 与产品方向矛盾，并使 Markdown 成为
  二等导入格式。
- **将 Markdown 作为 wikitext 之上的后处理层。** 两个解析器会在转义和链接上
  产生分歧；独立的内容模型让分发保持诚实。
- **在 Markdown 中启用原始 HTML。** 作者提供的 HTML 会绕过渲染器的
  转义保证。
- **批量转换现有页面。** wikitext 构造无法往返通过
  Markdown；内容模型分发使两者都保持正确。
