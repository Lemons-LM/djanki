# 0005 — 权限所有权与对象级检查

- 状态：已接受
- 日期：2026-11-20

## 背景

所有自定义权限都声明在 `WikiUser` 上，因此即使某个权限代号管辖的是页面或文件，它也带有
`user` 应用标签。用户组播种迁移还在 `migrate` 期间、在 Django 的 `post_migrate` 创建
`Permission` 行之前运行，导致全新数据库中的用户组为空。

## 决策

权限归属于其对象所对应的模型：

| 模型 | 权限 |
| --- | --- |
| `core.SiteConfig` | `read`、`edit_interface`、`edit_content_model`、`import_data`、`export_data` |
| `core.Page` | `edit_page`、`move_page`、`delete_page`、`protect_page`、`suppress_page` |
| `file.File` | `upload_file`、`move_file`、`delete_file` |
| `user.WikiUser` | `block_user`、`unblock_user`、`change_user_rights`、`send_email`、`bot` |

检查使用 Django 权限字符串（`core.edit_page`、`user.block_user` 等）。`MW_RIGHTS` 映射为
兼容层转换 MediaWiki 权限名。

用户组播种移至 `post_migrate` 接收器，加一个幂等的 `seed_groups` 管理命令。该接收器显式
确保权限存在，精确设置每个用户组的权限列表，并在某个权限代号缺失时抛出异常。

## 对象级检查

`apps/core/permissions.py` 暴露 `can(user, action, page=None)` 和 `require(...)`。
它组合：

- 全局 Django 权限；
- 账户状态（匿名、未激活、已删除、当前被封禁）；
- 页面保护级别（`open`、`autoconfirmed`、`sysop`）；
- 页面删除/隐藏可见性；
- 匿名读取时的 `SiteConfig.anonymous_read`。

Django 的 `AnonymousUser.has_perm()` 始终返回 `False`，因此匿名读取是显式处理的，而不是
通过认证后端处理。

## 后果

- 权限出现在正确的内容类型下，并出现在正确的 admin 区域。
- 全新数据库的用户组播种是确定性的。
- 服务调用 `require()`；DRF 权限类调用 `can()` 以尽早拒绝。
- 页面保护仍属于对象级；仅靠 Django 权限并不足够。

## 被否决的备选方案

- 将所有权限保留在 `WikiUser` 上：语义错误，且对 API 检查很别扭。
- 自定义扁平权限后端：更接近 MediaWiki 名称，但需要多得多的自定义认证代码。
- 在迁移内播种用户组：已证明会在权限存在之前失败。

## 后续工作

- 引入带历史与过期时间的完整 `Block` 模型（P1-4）。
- 增加结构化页面保护模型与日志（P2-2/P2-8）。
