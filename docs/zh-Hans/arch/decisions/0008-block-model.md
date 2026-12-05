# 0008 — 带历史与过期时间的封禁模型

- 状态：已接受
- 日期：2026-11-20

## 背景

`WikiUser` 最初将封禁状态存储在内联字段中：`is_blocked`、`block_page`、
`block_date_start` 和 `block_date_end`。这只能表示一个封禁，没有原因或
签发者历史，无法表示多个封禁，并且重复了
`is_active` / `is_deleted` 的含义。

## 决策

新增一个仅追加的 `user.Block` 模型：

- `target`、`blocked_by`（以及 `blocked_by_name` 快照）、`reason`
- `start_at`、`expires_at`（`None` 表示无限期）
- 解除字段：`unblocked_at`、`unblocked_by`、`unblocked_by_name`、`unblock_reason`
- 标志：`autoblock`、`no_create`、`is_deleted`

一个封禁在未解除/删除、已开始且尚未过期时处于生效状态。
`WikiUser.is_currently_blocked` 查询 `Block.active_for(user)`。`block_user` 和
`unblock_user` 服务是唯一的写入路径；解除封禁会解除所有生效的封禁。
API 暴露封禁/解封/历史端点，并要求 `user.block_user` /
`user.unblock_user`。

## 后果

- 完整的封禁历史、原因、签发者和过期时间都得以保留。
- 可以存在多个封禁行；生效状态是推导出来的，而非一个标志。
- 重新封禁会创建新行；解除封禁会解除所有生效的行。
- 内联用户字段被移除；调用方必须使用服务或反向关系。

## 被否决的方案

- 保留内联字段并添加审计表：仍然只有一个生效封禁，且状态重复。
- 只存储 `is_blocked` 并配一份单独的日志：无法低成本地回答“是否仍然生效？”。

## 后续工作

- IP 与网段封禁（当前模型以 `WikiUser` 为目标）。
- 自动封禁触发器和封禁申诉。
- 封禁与解封时的通知/邮件。
