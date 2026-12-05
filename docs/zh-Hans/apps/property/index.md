# Property 应用

property 应用负责分类投影。标题存放在 core 的 `properties` 槽位中，由 `core.TitleBinding` 投影；分类遵循相同模式。

## 事实来源

`properties.categories` 是分类标题的列表：

```json
{
  "schema": 1,
  "titles": {"primary": "Main Page", "aliases": []},
  "categories": ["Category:People", "Category:Stubs"]
}
```

标题可以带或不带 `Category:` 前缀书写。规范化使用命名空间 14 的 core 标题规范化器，因此下划线、空白、Unicode 和大小写行为与页面标题一致。其他命名空间中的分类会被拒绝。

## `CategoryBinding`

- `page` 外键，`namespace`（默认 14），`display_title`，`normalized_title`
- `created_revision`，`released_revision`，`created_at`，`released_at`
- 对活跃行 `(page, namespace, normalized_title)` 的部分唯一约束
- `(namespace, normalized_title, released_at)` 和 `(page, released_at)` 上的索引

行永远不会被物理删除。移除分类会释放其绑定；先前的页面关联仍可查询。多个页面可以属于同一分类，因此唯一性是按页面/分类的，而不是全局的。

## 服务与选择器

- `sync_category_bindings(page, revision, properties)` —— 在启动时注册到 core 投影注册表（`apps.core.projections`），因此每个修订都会同步分类，而无需 `core` 导入此应用。参见 [ADR 0011](../../arch/decisions/0011-projection-registry-and-parser-boundary.md)。
- 移动或交换分类页面标题会通过分类重命名处理器修订成员属性；分类绑定释放历史会与这些修订保持一致。整个操作与分类页面移动一起原子完成。
- `rebuild_category_bindings(check_only=False)` —— 从每个活跃页面的当前修订进行核对。
- `selectors.category_members(normalized_title, namespace=14, include_deleted_pages=False)` —— 分类的活跃成员；成员页面标题通过预取解析（每次列表查询 O(1) 次查询）。
- `selectors.category_binding_history(normalized_title, namespace=14)` —— 完整的绑定区间，最新在前。

管理命令：

```bash
uv run python manage.py rebuild_category_bindings --check
uv run python manage.py rebuild_category_bindings
```

软删除页面会释放其分类绑定；恢复会重新同步它们。

## 已移除的遗留模型

旧的 `Category` 和 `CategoryLog` 表（原始整数 ID，无外键）已被移除，其迁移也已重置。不要重新引入第二个分类事实来源。

## 测试

```bash
uv run pytest apps/property/tests -q
```
