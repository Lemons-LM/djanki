# 项目架构

本文档描述当前的核心架构。详细决策见 [ADR 索引](decisions/index.md)。

## 目标

Djanki 是用 Django 重写的 MediaWiki。设计目标是在边缘保留 MediaWiki 语义，同时使用更
整洁的内部模型：

- 事务性核心采用 Django/Python 而非 PHP。
- 一切皆为内容/属性，包括标题。
- 通过兼容适配器，MediaWiki 工具仍可使用。
- 使用版本化 REST API 而非 `api.php?action=...`。

## 组件边界

组件在版本化契约之后保持语言中立（ADR 0014）。事务性核心是单一组件并保持其一致性边界；
其实现语言可以改变，但未经新的 ADR 不跨进程拆分。解析与搜索已有首批进程内实现，并计划
成为 Rust 服务。无状态读取/网关层是构建时使用 Go 的自然位置。组件目录、契约与可替换性
检查清单见[组件](components.md)。

## 核心模型

```
Page
  current_revision ──► Revision ──► RevisionSlot ──► Content
  namespace            id (revid)     role=main       content_model
  revision_count       page_rev_number role=properties data (canonical text)
  redirect_target      parent_revision                 sha1 (dedup key)
  is_deleted           author / timestamps             size
  is_suppressed        comment / flags
        │
        ├── TitleBinding (projection)
        │     page, namespace, display_title, normalized_title
        │     is_primary, created_revision, released_revision
        │
        ├── CategoryBinding (projection, property app)
        │     page, namespace, display_title, normalized_title
        │     created_revision, released_revision
        │
        ├── PageProtection (current level per action, expiry)
        └── ProtectionLog (append-only changes)

user.WikiUser ──► user.Block (history, expiry, lift fields)
```

- `Content` 不可变，并基于 `(content_model, sha1)` 内容寻址。
- `Revision` 是一次编辑，并以槽位形式携带完整的页面快照。
- 每个修订恰好有一个 `main` 槽位和一个 `properties` 槽位。
- `Page.current_revision` 是唯一表示当前状态的指针。
- `TitleBinding` 与 `CategoryBinding` 是可重建投影；行只会被释放，绝不会被物理删除。
- `PageProtection` 按操作存储当前的结构化级别；`ProtectionLog` 记录每次变更。
- `Block` 是仅追加的封禁历史；活动状态由时间和解除字段派生。
- `SiteConfig` 是承载站点级权限与匿名读取标志的单例。

## 写入路径

```
API view / admin action
    └── service (transaction.atomic + permission check + base_revid check)
          ├── Content.get_or_create (canonicalize + SHA-1 dedup)
          ├── Revision + two RevisionSlots
          ├── Page.current_revision / revision_count update
          └── title binding diff (release removed, create new)
```

所有写入都通过 `apps/core/services/` 进行；信号不写入领域状态。

## 读取路径

```
title ─► normalize ─► active TitleBinding ─► Page
                    └─► redirect_target / alias ─► canonical primary binding
revid or p{page_id}-r{n} ─► Revision ─► slots ─► Content
```

## 不变量

1. 每个修订恰好有 `main` 与 `properties` 槽位（由服务强制）。
2. 每个未删除页面恰好有一个活动主标题。
3. 至多一个页面主动拥有一个 `(namespace, normalized_title)` 键。
4. 标题绑定行绝不会被删除；释放时设置 `released_at`。
5. 修订是完整的：未变更的槽位复用已有的 `Content` 对象。
6. `Revision.id` 是全局 revid；`(page, page_rev_number)` 在每个页面内唯一。
7. 变更操作需要 `base_revid`；不匹配会抛出 `EditConflict` 并回滚。
8. 所有写入都是原子的，并在服务层进行权限检查。

## 模块映射

| 路径 | 职责 |
| --- | --- |
| `apps/core/models/` | `Content`、`Revision`、`RevisionSlot`、`Page`、`TitleBinding`、`SiteConfig` |
| `apps/core/services/content.py` | 规范化、SHA-1 去重、属性校验 |
| `apps/core/services/revisions.py` | 修订创建、槽位不变量、revid 查找 |
| `apps/core/services/pages.py` | 创建/编辑/删除/恢复/保护/隐藏 |
| `apps/core/services/titles.py` | 标题同步、解析、重建 |
| `apps/core/services/moves.py` | 重命名、交换、重定向 |
| `apps/core/titles.py` | Python 侧标题规范化 |
| `apps/core/permissions.py` | 全局 + 对象级 `can()` / `require()` |
| `apps/core/selectors.py` | 读取辅助函数与分页 |
| `apps/api/` | DRF 序列化器、视图、URL 路由与错误信封 |
| `apps/user/groups.py` | 用户组矩阵与 `post_migrate` 播种 |
| `apps/user/services/blocks.py` | 封禁/解封服务 |
| `apps/property/` | `CategoryBinding` 投影服务与模型 |

## 当前范围

已实现：核心模型与服务、标题/类别/文件使用/模板/链接/外部链接投影、重定向、结构化保护
（含级联保护）、保护日志、封禁历史与过期、带自动封禁的 IP/网段封禁、权限组与对象检查、
REST API、只读 admin 视图、服务端渲染 Web UI、文件上传/存储、MediaWiki action-API 兼容
子集、监视列表、段落锁与合并提议、`/special/` 列表套件与维护操作，以及
[组件](components.md) 中契约背后的 Rust parse-v1/render-v1/markdown-v1/markdown-parser/search-v1
服务。SQLite/PostgreSQL CI、mypy、测试与全新数据库验证均已就位。

跟踪中的后续事项与推迟的未来目标（Scribunto/Lua、完整的 MediaWiki action-API 兼容、文件
类别、非 class/id 表格属性、非数字图片尺寸、由度量决定的 Go 读取层以及核心重写）列于
[TODO](../todo.md)。全局/中央特殊页面不是当前目标。
