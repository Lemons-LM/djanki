# 0003 — 标题作为属性与标题绑定

- 状态：已接受
- 日期：2026-11-20

## 背景

此前标题存在于三处：`Page.current_title`、JSON 数组 `PropRevision.titles`，以及唯一的
`PageTitleIndex`。它们可能彼此漂移，且 `PageTitleIndex.page` 是 `OneToOneField`，而其余
代码却假设一个页面可以拥有多个标题。删除标题还会丢失页面关联。

## 决策

标题是 `properties` 槽位的一部分：

```json
{
  "schema": 1,
  "titles": {
    "primary": "Main Page",
    "aliases": ["Home", "首页"]
  }
}
```

主标题驱动规范 URL 和页面标题。别名是额外的活动标题；解析别名会返回 301 到规范主标题 URL。

`TitleBinding` 是可重建投影：

- `page`、`namespace`、`display_title`、`normalized_title`、`is_primary`
- `created_revision`、`released_revision`、`created_at`、`released_at`

行绝不会被物理删除。释放标题会设置 `released_at`（活动判定谓词），并在可用时设置
`released_revision`。重新添加标题会创建新行，因此完整历史仍可查询。属性编辑是一次修订；
标题服务将期望的标题集合与活动绑定进行差异比较，并释放/创建行。

部分唯一约束：

- 活动 `(namespace, normalized_title)` —— 同一时间只有一个页面拥有某个标题。
- 每页活动主标题 —— `(page)`，其中 `is_primary` 且 `released_at IS NULL`。

## 后果

- “这个标题此前属于哪个页面？”只需对已释放的行执行简单查询。
- 标题编辑不会为每个标题创建一行日志；它们创建一次修订加上绑定差异。
- 删除页面会释放其所有标题，而不删除历史。
- 如果另一个页面此后占用了某个标题，恢复页面可能以 `TitleConflict` 失败。

## 被否决的备选方案

- 每页一个标题，仅使用重定向：更简单，但不支持真正的别名。
- 保留 `Page.current_title` 作为第二个事实来源：必然漂移。
- 释放时删除绑定行：会丢失产品要求的历史。

## 后续工作

- 增加一个由 `TitleBinding` 区间支撑的标题历史特殊页面。
- 如果将来需要跨命名空间别名，增加命名空间感知的别名策略。
