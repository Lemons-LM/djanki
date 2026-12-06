# 组件契约

Djanki 各组件之间版本化、与实现无关的契约，依据
[ADR 0014](../arch/decisions/0014-replaceable-components-and-language-neutrality.md) 的要求。
每份契约均声明其版本、请求与响应的结构，以及每个实现都必须通过的
一致性测试夹具。

| 契约 | 版本 | 契约文件 | 一致性测试夹具 | Python 适配器 |
| --- | --- | --- | --- | --- |
| Wikitext 解析器（事实） | 1 | [parse-v1.md](parse-v1.md) | `apps/parser/contracts/parse-v1.json` | `apps.parser.conformance` |
| Wikitext 渲染器（HTML） | 1 | [render-v1.md](render-v1.md) | `apps/parser/contracts/render-v1.json` | `apps.parser.conformance` |
| Markdown 渲染器（HTML） | 1 | [markdown-v1.md](markdown-v1.md) | `apps/parser/contracts/markdown-v1.json` | `apps.parser.conformance` |
| 搜索 | 1 | [search-v1.md](search-v1.md) | `apps/search/contracts/search-v1.json` | `apps.search.conformance` |
| 发件箱事件 | 1 | [events-v1.md](events-v1.md) | `apps/core/tests/test_outbox.py` 中的信封测试 | `apps.core.services.events` |
| 钩子与插件 | 1 | [hooks-v1.md](hooks-v1.md) | `apps/extension/tests.py` | `common.hooks`、`apps.extension.plugins` |

公开 REST API 契约由 `/api/schema/` 的 OpenAPI 生成，并在
[API 文档](../apps/api/index.md) 中描述；此处不再重复。内部同步契约位于
`/internal/v1/` 下，异步事件使用 [组件](../arch/components.md) 中所述的
版本化信封。

## 新增契约

1. 在此处编写页面并提升/声明版本。
2. 将规范夹具签入所属应用（JSON，而非仅文字说明）。
3. 在 CI 中添加一致性测试，包括一个可以通过的桩实现和一个
   故意写错、会失败的实现。
4. 从所属应用的 `docs/apps/<app>/index.md` 链接该契约。
