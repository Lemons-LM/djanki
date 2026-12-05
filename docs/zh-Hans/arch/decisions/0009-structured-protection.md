# 0009 — 结构化页面保护与保护日志

- 状态：已接受
- 日期：2026-11-20

## 背景

`Page.protection` 是一个未经校验的 JSON 对象。它没有过期时间，没有签发者，没有
原因，也没有历史。权限检查直接读取该 JSON，因此一个拼写错误或手动
数据库编辑就会静默改变安全行为。

## 决策

新增两个 core 模型：

- `PageProtection` —— 每个 `(page, action)` 一行当前记录，包含 `level`、`expires_at`、
  `set_by`、`set_by_name`、`set_at` 和 `reason`。唯一约束为
  `(page, action)`；已过期的行处于非生效状态，但会保留到下一次更新。
- `ProtectionLog` —— 仅追加的 `(old_level → new_level)` 记录，包含操作者、原因、
  过期时间以及变更时的当前修订。

`Page.protection_level(action)` 返回生效的保护级别或 `open`。
`protect_page` 服务会校验动作/级别，要求 `core.protect_page`，检查
`base_revid`，更新行并在同一事务中追加日志。`protection={}` 不是
全部清除操作；请显式传入 `{"edit": "open"}`（或其他动作）。

## 后果

- 保护状态可查询且可强制执行，而无需解析自由形式的 JSON。
- 每次级别变更都可审计。
- 过期时间在读取时检查；正确性不依赖后台任务。
- `Page.protection` 被移除；序列化器将 `protection` 暴露为简单的
  `action → level` 映射，将 `protections` 暴露为完整的行。

## 被否决的方案

- 保留 JSON 并添加日志：仍然没有校验或过期语义。
- 每个保护事件一行并计算出生效行：查询更复杂。
- 将保护状态存储为修订：保护是操作状态，不是页面内容。

## 后续工作

- 级联保护（已实现：保护一个页面也会保护通过模板绑定
  嵌入到该页面的页面）。
- 保护过期通知。
- 专用的日志搜索/特殊页面。
