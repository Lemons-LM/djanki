# 0010 — 分类绑定投影

- 状态：已接受
- 日期：2026-11-20

## 背景

property 应用包含遗留的 `Category` 和 `CategoryLog` 表，使用原始的
`page_id` / `category_id` 整数。它们不是外键，没有与
统一的修订模型集成，而且日志写入方法是坏的。分类是
页面属性的一部分，因此遗留表重复了事实来源。

## 决策

用 `property.CategoryBinding` 替换遗留表：

- `page` 外键、`namespace`（默认为分类命名空间 14）、`display_title`、
  `normalized_title`
- `created_revision`、`released_revision`、`created_at`、`released_at`
- 部分唯一约束：生效的 `(page, namespace, normalized_title)`
- 行只会被释放，从不被删除，因此成员关系历史仍可查询

`properties.categories` 是一个分类标题列表。`sync_category_bindings()` 在
`create_revision()` 内部运行，并协调生效的行。多个页面可以共享同一个
分类，因此唯一性是按页面/分类的，而非全局的。`rebuild_category_bindings`
和一个管理命令会从当前修订重建投影。

## 后果

- 分类现在来源于与标题相同的修订/属性来源。
- 移除一个分类会释放其绑定并保留历史。
- 软删除页面会释放其分类绑定；恢复时会重新同步它们。
- 遗留的 `Category`/`CategoryLog` 表及其迁移被移除。

## 被否决的方案

- 保留独立的分类表并手动同步：两个事实来源。
- 只在 JSON 中存储分类成员关系并直接查询：没有可移植的索引。
- 将分类做成全局唯一关系：错误；多个页面共享一个分类。

## 后续工作

- 分类页面和成员列表（查询投影）。
- 分类重命名/移动语义。
- 批量导入后调度重建命令。
