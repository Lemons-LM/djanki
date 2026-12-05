# 解析器契约 v1

状态：当前。契约名称 `wikitext-parser`，版本 `1`。

[ADR 0014](../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
使解析器成为可替换组件：每个实现都必须暴露同一个版本化契约，并通过同一套
一致性测试套件。本文档是与实现无关的契约。进程内 Python 协议
`apps.core.services.parser.WikitextParser` 是一个适配器；`POST /internal/v1/parse`
背后的生产 Rust 服务是另一个。

## 服务端点

第一个面向生产的适配器是 `POST /internal/v1/parse`：

```bash
curl -X POST http://127.0.0.1:8000/internal/v1/parse \
  -H 'Content-Type: application/json' \
  -H "X-Djanki-Internal-Token: $DJANKI_INTERNAL_TOKEN" \
  -d '{"wikitext": "#REDIRECT [[Foo]]"}'
```

- 共享令牌来自 `DJANKI_INTERNAL_TOKEN` 环境设置。当它为空时，路由返回 `404`，
  如同不存在；缺失或错误的令牌会在标准错误信封中返回 `403`。
- 请求必须是 JSON，包含一个最多 1,000,000 个字符的 `wikitext` 字符串；多余
  字段会被忽略。
- 成功的响应带有 `X-Djanki-Contract: wikitext-parser/1`。
- 该路由被排除在公开 OpenAPI 文档之外；部署还必须将 `/internal/` 置于公共
  入站之外。

本契约有两个实现：

- 上述 Django 路由（`apps/api/views/internal.py`），由已注册的进程内引擎支撑；
- `services/parser` 中的 Rust 服务，它在 `cargo test` 下通过相同的
  `parse-v1.json` 夹具，并在 `DJANKI_PARSER_BIND`（默认 `127.0.0.1:8787`）
  上提供相同路由。

设置 `DJANKI_PARSER_SERVICE_URL` 可让 Django 的解析器边界调用 Rust 服务
（`apps/parser/remote.py`）。客户端会校验 `X-Djanki-Contract`，并在失败或发生
漂移时抛出 `parser_service_error`（HTTP 502）。

## 请求

语义输入是一个 wikitext 文档：

```json
{"wikitext": "string"}
```

解析选项保留给后续的新增版本；v1 实现必须接受其缺失。任何实现都不得依赖
Python、Django 或特定的正则引擎。

## 响应

```json
{
  "redirect_target": "Foo",
  "link_targets": ["Foo", "Bar"],
  "template_targets": ["Greeting"],
  "sections": ["History"],
  "categories": ["Science"],
  "images": ["Photo.jpg"],
  "external_links": ["https://example.com"]
}
```

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `redirect_target` | `string \| null` | 来自首行 `#REDIRECT` / `#重定向` 指令的标题，或 `null`。 |
| `link_targets` | `string[]` | 按文档顺序的原始 `[[...]]` 目标，已移除标题说明和周围空白。重定向目标自身的链接也包含在内。 |
| `template_targets` | `string[]` | 按文档顺序的原始 `{{...}}` 嵌入名称，不含参数。模板参数（`{{{...}}}`）和不完整的调用不会被报告。 |
| `sections` | `string[]` | 按文档顺序的标题文本，不含周围的 `=` 标记。 |
| `categories` | `string[]` | 按文档顺序的分类链接目标，不含已注册的命名空间前缀或标题说明。 |
| `images` | `string[]` | 按文档顺序的文件/图片链接目标，不含已注册的命名空间前缀或标题说明。 |
| `external_links` | `string[]` | 来自 `[https://… label]` 语法的绝对 http(s) URL，按文档顺序，已去重。其他协议会被忽略。 |

当前版本仅返回结构化事实。渲染后的 HTML 和章节结构是后续契约版本的新增字段；
新增字段向后兼容，删除字段或改变字段类型需要新版本。

## 一致性测试套件

规范用例签入于
[`apps/parser/contracts/parse-v1.json`](../../apps/parser/contracts/parse-v1.json)。
该 JSON 是事实来源，以便 Python、Rust 及任何未来的 Go 实现运行完全相同的用例。
每个用例为
`{"name", "wikitext", "expected": {"redirect_target", "link_targets",
"template_targets", "sections", "categories", "images", "external_links"}}`。
用例名唯一；文件声明 `"contract": "wikitext-parser"` 和 `"version": 1`。

Python 适配器使用 `apps.parser.conformance`：

```bash
uv run pytest apps/parser/tests.py -q
```

`check_parser_conformance(parser)` 返回失败行列表（为空表示通过），
`assert_parser_conformance(parser)` 抛出 `AssertionError`。测试套件对以下
实现运行这些用例：

- `RegexWikitextParser`，参考的进程内引擎；
- `ContractFixtureParser`，一个重放夹具的桩替代实现，证明契约不依赖参考引擎的
  内部实现；
- `BrokenParser` 和 `ExplodingParser`，它们必须失败，证明该套件不是形同虚设。

## 版本规则

1. 契约名称和版本在夹具和本页中声明。
2. 新增的响应字段在主版本内向后兼容；消费者必须忽略未知字段。
3. 删除字段、改变其类型或含义需要新的 `parse-v[N].json` 夹具和此处的新页面。
4. 过时的实现会在 CI 中使该套件失败；一致性测试是关卡，而不是一份手工填写的
   清单。
