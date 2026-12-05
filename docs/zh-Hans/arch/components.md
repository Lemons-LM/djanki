# 组件与可替换性

本文档把 [ADR 0014](decisions/0014-replaceable-components-and-language-neutrality.md)
转化为可操作的规则：组件目录、组件之间的契约，以及判断一个组件是否真正可替换的检查清单。

规则不是“任何语言、任何时间”。规则是：**一个组件只有在版本化契约、单一数据所有权、
仅通过网络通信、独立部署并通过一致性测试套件之后才可替换。** 语言是该契约背后的实现细节。

## 原则

1. **契约优先。** 组件之间不得通过导入代码、共享内存、共享 ORM 模型或 `pickle` 通信。
   跨组件调用通过 HTTP/gRPC 或消息总线进行。
2. **每张表一个写入者。** 每张表只有一个写入组件。其他组件的读取通过 API、读模型或事件进行。
3. **语言不是接口。** 任何契约都不得提及 Python、Go、Rust、Django 或某个具体搜索引擎。
4. **事务性核心是一个组件。** `core` 写入路径可以更换实现语言，但未经新的 ADR 不得
   跨进程拆分。
5. **抽取必须名副其实。** 只有当需要独立扩缩容、有可度量的语言级性能收益，或出于
   爆炸半径/安全原因时，才抽取服务。带清晰接缝的模块化单体是默认选择。
6. **可替换性是测试出来的，不是声称出来的。** 一个桩实现必须能够替换该组件，并在 CI 中
   通过相同的一致性测试。

## 组件目录

| 组件 | 拥有 | 契约 | 当前实现 | 首个目标 | 拆分触发条件 |
| --- | --- | --- | --- | --- | --- |
| 核心写入服务（`core`） | 页面、修订、槽位、内容、标题、保护、权限、封禁 | `/internal/v1/...` + 发件箱事件 | Django/Python | Django/Python | 写入吞吐量或团队边界（不太可能） |
| 公共 API（`api`） | MediaWiki 兼容的 REST 接口 | `/api/schema/` 上的 OpenAPI 3 | DRF/Python | DRF/Python，可选由 Go 网关前置 | 源站读取 QPS、认证或限流需求 |
| 解析器（`parser`） | 无状态内容解析与 HTML 转换 | `POST /internal/v1/parse`（parse-v1）、`parse-markdown`（markdown-parser v1）、render-v1、markdown-v1 | Rust 服务 `services/parser` + Python 回退 | 为每个契约交付 Rust 实现 | 已决定：首个生产实现即为 Rust |
| 搜索索引器（`search`） | 由变更派生出的搜索索引状态 | 消费 `revision.*` / `page.*` 事件 | 由发件箱 sink 供给并支持全量重建的 Rust 服务 `services/search` | 持久化 + tantivy | 索引持久化与规模 |
| 搜索查询（`search`） | 查询结果与摘要片段 | `GET /internal/v1/search` | Rust 服务 `services/search`；数据库投影回退 | Rust + tantivy，或 OpenSearch | 搜索相关性与规模 |
| 读取 API / 网关 | 无状态读取、认证、聚合、限流 | 公共 OpenAPI | 尚未构建 | Go | 由度量决定：源站读取 QPS 或框架 CPU |
| Web UI（`webui`） | 浏览器呈现 | 仅公共 API | Django 模板（已实现） | 待定 | UI 工作 |
| 文件服务（`file`） | 文件元数据、二进制存储与使用情况 | 元数据 API + S3 兼容存储 | Django 存储 + `FileUsageBinding`（已实现） | 待定 | 存储规模 |
| Workers（`core`、`search`） | 重建、缓存失效、索引 | 事件与任务契约 | Django 管理命令 + 发件箱中继 | Go 或 Rust workers | 批处理规模 |

该目录刻意保持精简。将某一行拆成多个服务需要新的 ADR，并明确一致性边界与故障模型。

## 当前契约状态

| 组件 | 版本化契约 | 一致性测试 |
| --- | --- | --- |
| 解析器 | [parse-v1](../contracts/parse-v1.md)、[markdown-parser v1](../contracts/parse-markdown-v1.md)、[render-v1](../contracts/render-v1.md) 与 [markdown-v1](../contracts/markdown-v1.md)，fixtures 位于 `apps/parser/contracts/` | `apps/parser/tests.py`（Python 参考实现、桩实现与错误实现）与 `services/parser` 的 `cargo test`（Rust） |
| 公共 API | `/api/schema/` 上的 OpenAPI 3 | `apps/api/tests/` |
| 核心写入服务 | 尚未编写为 `/internal/v1/` 契约；由服务测试覆盖 | `apps/core/tests/` |
| 内部端点 | `POST /internal/v1/parse` 上的 [parse-v1](../contracts/parse-v1.md)；`POST /internal/v1/parse-markdown` 上的 [markdown-parser v1](../contracts/parse-markdown-v1.md)；`GET /internal/v1/search` 上的 [search-v1](../contracts/search-v1.md)；共享令牌保护 | `apps/api/tests/test_internal_api.py` |
| 搜索 | [search-v1](../contracts/search-v1.md)，fixture 为 `apps/search/contracts/search-v1.json` | `apps/search/tests.py`（数据库、桩实现与错误后端）与 `services/search` 的 `cargo test`（Rust） |
| 事件 / 发件箱 | [events-v1](../contracts/events-v1.md)；`revision.created/deleted/restored` 与 `page.deleted/restored` 以事务方式写入 | `apps/core/tests/test_outbox.py` —— 记录、回滚、中继重试与幂等重跑 |

解析器（事实提取与渲染）、搜索与事件都已检入契约和测试，其他实现可以通过这些测试，CI 也将
这些套件作为明确的契约一致性步骤运行。Rust 解析器通过两套 fixtures，Django 通过
`DJANKI_PARSER_SERVICE_URL` 调用它。Rust 搜索服务通过 search-v1，由发件箱 sink 供给，并支持
全量重建；其索引通过仅追加日志持久化，相关性调优和更大规模的存储仍属未来工作。核心写入服务
仍缺少成文的 `/internal/v1/` 请求契约。

## 契约

### 公共 HTTP API

- OpenAPI 3 由 drf-spectacular 在 `/api/schema/` 生成。
- 路径在 `/api/v1/` 下版本化。
- 错误使用共享信封 `{"error": {"code", "message", "details"}}`。
- 变更操作仍必须提供 `base_revid`；冲突返回 `409`。

### 内部同步服务

- 路径位于 `/internal/v1/` 下，不通过公共入口暴露。
- 载荷为 JSON。热路径可以使用 gRPC/protobuf，但语义契约必须保持一致。
- 每次调用都有超时预算；调用方针对非幂等操作实现带抖动的重试与熔断。
- 服务暴露 `/healthz` 和 `/readyz`。

### 异步事件

事件通过事务性发件箱发布：事件行与领域变更在同一事务中写入，随后由中继发布。这避免了
“数据库已提交但事件丢失（或反之）”的双写问题。

信封：

```json
{
  "id": "018f4c2a-...",
  "type": "revision.created",
  "version": 1,
  "occurred_at": "2026-12-03T06:00:00Z",
  "producer": "core",
  "payload": {}
}
```

- 投递语义为至少一次。消费者必须按 `id` 保持幂等。
- `version` 按事件类型独立计。附加字段向后兼容；破坏性变更需要新版本和迁移窗口。
- 传输方式（Redis Streams、NATS、Kafka）是运维选择，不属于契约。无论采用何种传输方式，
  消费者看到的信封都相同。

### 数据

- 迁移是 schema 的唯一权威来源。
- 外部读取方使用稳定的视图，而非基表。
- 任何组件都不得写入其他组件的表，包括“就这一次”。

## 可替换性检查清单

只有当每一项都勾选时，组件才可替换：

- [ ] 版本化契约已检入仓库。
- [ ] 存在一致性测试并在 CI 中运行。
- [ ] 桩实现可以替换该组件并通过测试。
- [ ] 组件拥有自己的数据；没有其他组件写入其表。
- [ ] 所有跨组件通信都通过网络或消息总线进行。
- [ ] 组件可独立部署（容器、健康/就绪检查）。
- [ ] 配置来自环境变量；没有共享文件系统或运行时状态。
- [ ] 故障隔离：定义了超时、重试、幂等与熔断。
- [ ] 可观测性：结构化日志、指标与带关联 id 的追踪。
- [ ] 已记录回滚与数据迁移方案。

## 已交付工作与未来目标

| 事项 | 状态 |
| --- | --- |
| 契约与目录 | 已为解析器（parse-v1、render-v1、markdown-v1）、搜索（search-v1）与事件（events-v1）交付，一致性套件在 CI 中运行 |
| Rust 解析器服务 | 已为 parse-v1/render-v1/markdown-v1 交付；Django 通过 `DJANKI_PARSER_SERVICE_URL` 使用它 |
| 事务性发件箱 | 已交付：修订与页面事件在写入事务中写入，并以至少一次方式中继 |
| Rust 搜索索引器/查询 | 已交付：`services/search` 通过 search-v1，由发件箱 sink 供给，支持全量重建并通过仅追加日志持久化 |
| 搜索规模 | 运维事项：当索引大小或相关性需要时评估 tantivy/OpenSearch；契约保持稳定 |
| Go 读取/网关层 | 未来目标，当性能分析表明源站读取 QPS 或框架 CPU 足以证明其必要时再评估 |
| 核心实现语言更换 | 长期未来目标，尚未排期 |

## 架构约束

- 默认采用微服务。
- 在出现第二个消费者之前就提供多语言 SDK。
- 将事务性核心拆分到多个进程。
- 组件之间共享数据库写入。
- 为了语言纯粹性而重写一个可工作且已测试的组件。
