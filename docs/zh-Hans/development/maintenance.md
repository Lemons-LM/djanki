# 维护脚本

Django management command 就是 Djanki 的维护脚本。它们以系统权限运行，绕过浏览器
权限检查；幂等命令可以安全地重复执行。浏览器的 `Special:Maintenance` 页面负责投影
重建；下面的命令负责账号引导和必须在 shell 中运行的操作任务。

## 系统账号

两个非活动账号对应 MediaWiki 的系统身份：

| 账号 | 用途 |
| --- | --- |
| `Maintenance script` | 无人值守授权、重建和引导操作的操作者。不能登录。 |
| `MediaWiki default` | 默认/安装内容的操作者。不能登录。 |

```bash
uv run python manage.py ensure_system_users
```

命令创建两者，使用不可用密码且不加入任何组。如果已有真实活动账号占用了其中一个
名称，则保持原样；命令会报告账号是否处于活动状态。

## 引导与授权

```bash
# 修复已有用户但没有行政员的 wiki。
uv run python manage.py bootstrap_bureaucrat

# 创建或提升账号（等价于 MediaWiki createAndPromote.php）。
uv run python manage.py create_and_promote "Admin" \
  --password "a-long-password" --bureaucrat --sysop --reason "initial admin"
```

`bootstrap_bureaucrat` 在没有活动行政员时，把最早的活动、未删除账号提升为行政员。
`create_and_promote` 创建账号（必须提供密码）或更新已有账号，并可授予
`--bureaucrat`、`--sysop`、`--interface-admin`、`--suppress` 和 `--bot`。空 wiki 上
创建的第一个账号也会自动成为行政员；第一个自助注册账号在 `register_user` 中获得
行政员。

两个命令产生的授权在 `GroupGrant.granted_by_name` 中归属于 `Maintenance script`；
维护脚本没有会话，也没有 `change_user_rights` 权限，所以使用低层 `grant_group`
写入。

## 权限层级

- 管理员（`sysop`）管理普通组（目前是 `bot`）。
- 行政员管理所有可分配组，包括 `sysop`、`bureaucrat`、`interface-admin` 和
  `suppress`。
- 服务层强制执行层级；`Special:UserRights` 也会过滤选项。
- 拒绝修改自己，以及移除最后一位活动行政员。

## MediaWiki 命令映射

| MediaWiki 维护脚本 | Djanki 命令 |
| --- | --- |
| `maintenance/createAndPromote.php` | `manage.py create_and_promote` |
| `maintenance/update.php` | `manage.py migrate` |
| `maintenance/runJobs.php` | `manage.py relay_outbox` |
| `maintenance/rebuildRecentChanges.php` | `manage.py rebuild_link_bindings` / `rebuild_title_bindings` |
| `maintenance/populateCategory.php` | `manage.py rebuild_category_bindings` |
| `maintenance/rebuildSearchIndex.php` | `manage.py rebuild_search_index` / `push_search_index` |
| `maintenance/rebuildFileCache.php` | `manage.py rebuild_file_usage` |
| `maintenance/rebuildLocalisationCache.php` | `manage.py extract_interface_messages` / `rebuild_interface_messages` |
| `maintenance/rebuildTemplates.php` | `manage.py rebuild_template_bindings` |
| `maintenance/deleteOldRevisions.php` | `manage.py gc_content`（内容 GC，不是版本删除等价物） |

`manage.py sync_user_rights` 应用过期授权；建议从 cron 或定时器运行。
`manage.py seed_groups` 恢复初始化的组和权限集。相同重建操作也在
`/special/maintenance/` 提供给偏好浏览器的界面管理员。
