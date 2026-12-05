# 搜索契约 v1

状态：当前。契约名称 `search`，版本 `1`。

[ADR 0014](../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
将搜索拆分为索引器和查询服务。本文档是二者的与实现无关的契约。数据库
`SearchDocument` 投影和未来的 Rust/tantivy 服务是两个实现。

## 服务端点

第一个适配器是 `GET /internal/v1/search`：

```bash
curl -G http://127.0.0.1:8000/internal/v1/search \
  -H "X-Djanki-Internal-Token: $DJANKI_INTERNAL_TOKEN" \
  --data-urlencode 'q=lighthouse' --data 'limit=20' --data 'offset=0'
```

- 共享令牌来自 `DJANKI_INTERNAL_TOKEN`；未设置令牌返回 `404`，缺失或错误的
  令牌会在标准错误信封中返回 `403`。
- `q` 为必填；`limit`（1–100，默认 20）和 `offset`（默认 0）为可选。
- `user=<username>` 以该用户身份运行查询并执行其读取权限。省略时调用方为
  匿名，`SiteConfig.anonymous_read` 适用。未知用户名会得到 `400` 校验错误，
  绝不会静默回退为匿名。
- 成功的响应带有 `X-Djanki-Contract: search/1`。
- 该路由被排除在公开 OpenAPI 文档之外；部署还必须将 `/internal/` 置于公共
  入站之外。

有两个实现满足本契约：

- 上述 Django 路由，由数据库投影支撑；
- `services/search` 中的 Rust 服务（仅追加日志持久化，启动时重放），它在
  `cargo test` 下通过 `apps/search/contracts/search-v1.json`，并提供
  `GET /internal/v1/search` 以及索引维护路由
  （`POST /internal/v1/index`、`DELETE /internal/v1/index/{page_id}`、
  `POST /internal/v1/index/reset`）。

设置 `DJANKI_SEARCH_SERVICE_URL` 可让 Django 内部端点查询 Rust 服务。发件箱
接收端 `apps.search.services.remote.push_event` 使索引保持同步，
`push_search_index` 执行完整重建。

## 索引文档

索引器会为每个当前页面修订接收一个文档：

```json
{
  "title": "Coast",
  "text": "A lighthouse stands by the coast.",
  "properties": {"infobox": {"climate": "Temperate"}}
}
```

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `title` | `string` | 页面主标题。 |
| `text` | `string` | 规范化的 main 槽位文本。 |
| `properties` | `object` | 额外的可搜索属性（infobox 及类似内容），为匹配而以排序键序列化。 |

索引器为每个文档分配一个稳定的页面 id（`page_id`），并记录来源
`revision_id`；查询响应会返回两者。再次索引同一页面会替换其先前的文档。

## 查询

```json
{"query": "lighthouse", "limit": 20, "offset": 0}
```

| 字段 | 类型 | 默认值 | 含义 |
| --- | --- | --- | --- |
| `query` | `string` | 必填 | 要匹配的不区分大小写的子串。空查询或仅含空白的查询返回无结果。 |
| `limit` | `integer` | `20` | 最多返回的命中数。实现会将其限制为 `100`。 |
| `offset` | `integer` | `0` | 要跳过的开头命中数。 |

## 响应

```json
{
  "results": [
    {"page_id": 1, "revision_id": 10, "title": "Coast", "snippet": "…lighthouse stands…"}
  ]
}
```

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `page_id` | `integer` | 稳定的页面标识符。 |
| `revision_id` | `integer` | 提供被索引内容的修订。 |
| `title` | `string` | 主标题。 |
| `snippet` | `string` | 非空的纯文本摘录；当匹配位于被索引内容中时，包含查询内容（不区分大小写）。 |

### v1 固定的语义

- 匹配是在标题、正文和序列化属性上的不区分大小写子串匹配。
- 已删除和已隐藏的页面绝不会被返回。
- 读取权限由调用服务强制执行；后端不做授权。
- 每个 `page_id` 在每次响应中最多出现一次。
- `limit`/`offset` 会被遵守。

### v1 未固定的内容

结果排序有意不作规定：v1 允许当前的标题优先、最新优先排序，或未来的相关性
引擎，而无需更改契约。消费者不得依赖排序。更改匹配模式或字段含义需要新的
契约版本。

## 一致性测试套件

规范语料和查询用例签入于
[`apps/search/contracts/search-v1.json`](../../apps/search/contracts/search-v1.json)。
该 JSON 声明契约名称和版本、一个文档 `corpus`，以及带有 `expected_keys`、
可选 `max_results`、可选 `snippet_contains_query` 和可选 `limit`/`offset`
的查询 `cases`。

Python 实现需实现 `apps.search.conformance.SearchBackend`：

```python
class SearchBackend(Protocol):
    def reset(self) -> None: ...
    def index(self, document: IndexDocument) -> int: ...
    def search(self, query: str, *, limit: int = 20, offset: int = 0) -> list[SearchHit]: ...
```

`check_search_conformance(backend)` 索引语料并返回失败行（为空表示通过）；
`assert_search_conformance(backend)` 在失败时抛出异常。测试对以下实现运行
该套件：

- `apps.search.backends.DatabaseSearchBackend`，参考实现；
- `InMemorySearchBackend`，一个独立的实现，证明引擎中立性；
- `EmptySearchBackend`，它必须失败，证明该套件不是形同虚设。

运行：

```bash
uv run pytest apps/search/tests.py -q
```

## 版本规则

[parse-v1](parse-v1.md#versioning-rules) 中的规则原样适用：新增字段向后兼容，
删除字段或改变字段类型需要新的夹具和页面，且每个实现都必须在 CI 中通过已
签入的套件。
