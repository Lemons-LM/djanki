# 公共工具

`common/` 存放不导入任何 `apps.*` 的跨包辅助工具：

- `utils.actor_name` —— 用于修订和操作作者的显示名或 IP。
- `admin` —— 由各应用 admin 注册共享的只读 admin 基类。

领域特定的辅助工具留在其所属应用中：

- 标题规范化：`apps/core/titles.py`
- 权限：`apps/core/permissions.py`
- 读取选择器：`apps/core/selectors.py`
- 内容规范化：`apps/core/services/content.py`

仓库根目录下的 `infrastructure/` 仍是一个空占位符，用于
部署和提取工作（例如 Go 读/网关层）。只有当辅助工具确实被多个应用共享且没有领域
依赖时，才将其移入 `common/`；只有当代码属于部署
而非领域时，才将其移入 `infrastructure/`。
