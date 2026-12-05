# 0002 — 全局 revid 与每页修订号

- 状态：已接受
- 日期：2026-11-20

## 背景

MediaWiki 暴露一个全局数字 `revid`（`oldid`）和一个 `parentid`。外部工具、永久链接、
最近更改与日志都依赖它。最初的项目有两个独立的自增序列，因此不存在全局修订标识。

## 决策

- `Revision.id` 是全局 `BigAutoField`，也是规范 `revid`，兼容 MediaWiki `oldid` 查找。
  允许出现空洞。
- `Revision.page_rev_number` 是从 1 开始的每页序列，并有
  `unique(page, page_rev_number)`。
- 公开的可读 slug 是 `p{page_id}-r{page_rev_number}`（例如 `p42-r7`）。它是路由别名，
  不是数据库键。
- 内部外键始终使用 `Revision.id`。slug 由修订查找层解析，并与该修订实际的页面和编号
  进行核对。

## 后果

- API 和 URL 同时接受 `/api/v1/revisions/12345/` 与 `/api/v1/revisions/p42-r7/`。
- 日志与投影可以引用一个全局修订 ID。
- 每页编号提供简短、人类可读的永久链接，而全局 ID 仍保持 MediaWiki 兼容。
- `page_rev_number` 在行锁下使用 `Page.revision_count` 分配；唯一约束是并发兜底。

## 被否决的备选方案

- 以 `pageid-revid` 作为主键：键更大、需要复合外键、额外解析，且仍不能提供全局排序。
- ULID/UUIDv7 主键：现代且对分布式友好，但破坏了数字 `oldid` 兼容性，并使索引更大。
- 跨两个修订表共享数据库序列：无法移植到 SQLite。

## 后续工作

- 为导入和手动数据修复增加 `repair_revision_counters()`。
