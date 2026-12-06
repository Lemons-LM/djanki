# Search 应用

`apps.search` 为每个页面的当前修订维护一个可重建的 `SearchDocument`。`SearchConfig.ready()` 在 core 投影注册表中注册同步；标题、正文文本和序列化属性会在事务中建立索引。初始后端是可移植的数据库 `icontains` 匹配，带标题优先的元数据和纯文本摘要，而不是外部搜索引擎或 FTS 排序。

## 接口

- `GET /api/v1/search/?q=...` 返回分页的页面 ID、标题、修订 ID 和摘要。搜索需要 `core.read`，并从结果中省略已删除/已隐藏页面；索引行会被保留以保持重建一致性。
- 运行 `uv run python manage.py rebuild_search_index` 重建索引，或传入 `--check` 在不写入的情况下报告漂移。
- 搜索仅使用当前修订；历史内容和文件元数据不包含在内。

## 契约与一致性

版本化、与引擎无关的契约是 [search-v1](../../contracts/search-v1.md)。其规范语料和查询用例位于 `apps/search/contracts/search-v1.json`；Python 适配器是 `apps.search.conformance`，参考后端是 `apps.search.backends.DatabaseSearchBackend`。测试会让套件针对数据库后端、独立的内存后端和故意破坏的后端运行，因此套件不可能空泛通过。结果排序不属于 v1 的一部分：从更新时间顺序切换到相关性排序不会改变契约。

## Rust 服务与索引

[ADR 0014](../../arch/decisions/0014-replaceable-components-and-language-neutrality.md)
使搜索可替换。两个实现满足 search-v1：

- **Rust 服务** —— `services/search`（仅追加的事件日志持久化，启动时重放）。`cargo test` 运行签入的 search-v1 fixture。它在 `DJANKI_SEARCH_BIND`（默认 `127.0.0.1:8788`）上提供 `GET /internal/v1/search`，以及 `POST /internal/v1/index`、`DELETE /internal/v1/index/{page_id}` 和 `POST /internal/v1/index/reset`，由 `DJANKI_INTERNAL_TOKEN` 门控。设置 `DJANKI_SEARCH_INDEX_PATH` 可将索引持久化为启动时重放的仅追加 JSONL 日志；不设置则索引在内存中。
- **数据库投影** —— 使用 `icontains` 匹配的 `SearchDocument`，是公共 REST API 和 Web UI 的默认查询路径。

两种实现都排除 `MediaWiki` 命名空间（界面配置不是内容）以及被隐藏的当前修订。数据库
投影会删除对应行，远程索引器及其数据库复核都拒绝索引或返回这些页面。

当设置了 `DJANKI_SEARCH_SERVICE_URL` **并且** `DJANKI_OUTBOX_SINK` 指向 `apps.search.services.remote.push_event` 时，Django 会将内部搜索端点切换到 Rust 服务；否则仍使用数据库路径（fail closed）。远程命中在返回前会重新对照数据库可见性规则检查，因此过期的索引无法泄露已删除或已隐藏页面。客户端通过 `common.utils.internal_urlopen` 打开内部 URL，绕过系统与环境 HTTP 代理，内部令牌不会被转发给环境代理。索引维护由发件箱驱动：

```bash
# keep the Rust index in step with revision/page events
DJANKI_OUTBOX_SINK=apps.search.services.remote.push_event \
DJANKI_SEARCH_SERVICE_URL=http://127.0.0.1:8788 \
DJANKI_INTERNAL_TOKEN=... \
uv run python manage.py relay_outbox

# full rebuild after a restart (the index is in memory)
DJANKI_SEARCH_SERVICE_URL=http://127.0.0.1:8788 \
DJANKI_INTERNAL_TOKEN=... \
uv run python manage.py push_search_index
```

sink 在 `revision.created/deleted/restored` 和 `page.restored` 时 upsert 当前文档，并在 `page.deleted` 时移除它。只有当页面存活、未被页面隐藏且其当前修订未被隐藏时，文档才会被索引。完整重建会重置索引并推送每个可见的当前页面。

## 限制

Rust 索引通过 `DJANKI_SEARCH_INDEX_PATH` 持久化（仅追加 JSONL，启动时重放）；如果未设置该变量，重启后需要运行 `push_search_index`。相关性排序（tantivy/OpenSearch）仍留待后续。在网关层建成之前，数据库投影仍是公共读取路径；两者满足同一契约。数据库路径先按标题匹配排序，再按更新时间；Rust 索引先按标题匹配排序，再按页面 ID。顺序不由 search-v1 固定。
