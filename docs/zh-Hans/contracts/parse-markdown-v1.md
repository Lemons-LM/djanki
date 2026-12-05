# Markdown 解析器契约 v1

状态：当前。契约名称 `markdown-parser`，版本 `1`。

[ADR 0014](../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
使解析器成为可替换组件。因此原生 Markdown（ADR 0015）拥有自己的、与引擎无关的
事实契约，与用于 wikitext 的 [parse-v1](parse-v1.md) 和用于渲染的
[markdown-v1](markdown-v1.md) 并列。

## 服务端点

`POST /internal/v1/parse-markdown`：

```bash
curl -X POST http://127.0.0.1:8787/internal/v1/parse-markdown \
  -H 'Content-Type: application/json' \
  -H "X-Djanki-Internal-Token: $DJANKI_INTERNAL_TOKEN" \
  -d '{"markdown": "[[Foo]] {{Bar}} [x](https://example.com)"}'
```

- 共享令牌来自 `DJANKI_INTERNAL_TOKEN`。当它为空时，Django 路由返回 `404`；
  Rust 服务也如此。
- 请求必须是 JSON，包含一个最多 1,000,000 个字符的 `markdown` 字符串。
- 成功的响应带有 `X-Djanki-Contract: markdown-parser/1`。
- Django 路由被排除在公开 OpenAPI 文档之外。

## 请求

```json
{"markdown": "string"}
```

任何实现都不得依赖 Python、Django 或特定的 Markdown 库。

## 响应

```json
{
  "link_targets": ["Foo"],
  "template_targets": ["Bar"],
  "external_links": ["https://example.com"],
  "images": ["Photo.png"]
}
```

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `link_targets` | `string[]` | 按文档顺序的原始 `[[...]]` 目标，已移除标题说明和周围空白，并去重。 |
| `template_targets` | `string[]` | 按文档顺序的原始 `{{...}}` 嵌入名称，不含参数，已去重。 |
| `external_links` | `string[]` | 来自行内 `[label](https://…)` 链接和自动链接 `<https://…>` 的绝对 `http`/`https` URL，按文档顺序，已去重。 |
| `images` | `string[]` | 来自 `[[File:...]]` / `[[Image:...]]` 的文件/图片链接目标，按文档顺序，不含命名空间前缀。 |

图片（`![alt](…)`）、相对链接、仅片段链接、`mailto:` 及其他协议不会作为
外部链接报告。调用方使用 `apps.core.titles.normalize_title` 规范化链接和嵌入
目标；契约仅报告原始目标。

## 一致性测试套件

规范用例位于
[`apps/parser/contracts/parse-markdown-v1.json`](../../apps/parser/contracts/parse-markdown-v1.json)。
每个用例为
`{"name", "markdown", "expected": {"link_targets", "template_targets",
"external_links", "images"}}`。文件声明 `"contract": "markdown-parser"`
和 `"version": 1`。

Python 适配器使用 `apps.parser.conformance`：
`check_markdown_conformance()` 返回失败行，`assert_markdown_conformance()`
在任一失败时抛出异常。Rust 服务在 `cargo test` 下运行同一夹具。新增字段是
向后兼容的；删除字段或改变其类型需要新版本。
