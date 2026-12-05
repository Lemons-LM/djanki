# 0007 — 内容存储与迁移重置

- 状态：已接受
- 日期：2026-11-20

## 背景

内容必须不可变、可哈希，并且能在 SQLite（开发）与 PostgreSQL（生产）之间移植。JSON 属性还需要确定性的哈希以便去重，而如果数据库对 `jsonb` 键的规范化方式不同，这一点就会变得棘手。仓库中没有生产数据，现有迁移编码的模型不兼容，并且存在循环的非空外键。

## 决策

- 将内容存储在 `Content.data` 中，类型为 `TextField`：
  - 文本模型：原始字符串；
  - JSON：规范化 JSON 文本，使用 `ensure_ascii=False`、`sort_keys=True`、
    紧凑分隔符和 `allow_nan=False`。
- `Content.sha1` 是 UTF-8 字节的 SHA-1；`Content.size` 是字节长度。
- 唯一约束 `(content_model, sha1)` 提供去重能力。`get_or_create_content()` 会验证
  已存在的行数据是否匹配，否则抛出 `ContentHashCollision`。
- 属性查询使用投影（`TitleBinding`，之后的 `CategoryBinding`），而不是
  临时的 JSON 查询，从而保持 SQLite 与 PostgreSQL 行为一致。

## 迁移重置

由于没有真实数据：

- 删除 `core/migrations/0001_initial.py` 和 `0002_initial.py`。
- 删除 `user/migrations/0002_auto_20260410_1706.py` 和 `0003_alter_wikiuser_options.py`。
- 保留 `user/0001_initial.py`；在权限变更后重新生成 user options。
- 生成全新的 `core/0001`、`file/0001` 和 `property/0001`。
- 在一个小型数据迁移中填充 `SiteConfig`；在 `post_migrate` 中填充用户组，绝不放在
  迁移中。

本地开发者必须删除自己的开发数据库并重新运行 `migrate`。不要
使用 `--fake`。`DJANGO_DB_PATH` 可以让 SQLite 指向一个临时文件，用于全新迁移
测试和 CI。

## 后果

- 跨后端具有确定性的去重能力。
- SHA-1 与 MediaWiki 元数据一致且开销低；发生碰撞会被检测出来，而不会
  静默损坏内容。
- JSON 无法直接用 ORM 键查询；投影是受支持的路径。
- 迁移重置会有意破坏现有的本地数据库。

## 被否决的方案

- 用 `JSONField` 存属性内容：后端相关的规范化，且哈希更难。
- 增量式 `RemoveField`/`AddField` 迁移：更复杂，且在没有数据的情况下毫无意义。
- 只用 SHA-256：更强，但 MediaWiki 兼容性更偏向 SHA-1；之后可以再加。

## 后续工作

- 添加未被引用的 `Content` 垃圾回收。
- 考虑在 SHA-1 之外同时存储 SHA-256，以提供纵深防御。
