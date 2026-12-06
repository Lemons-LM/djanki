# 开发文档

本节面向贡献者和未来的维护者。架构决策位于
[docs/arch/decisions](../arch/decisions/index.md)；应用行为位于
[docs/apps](../apps/index.md)。

| 文档 | 用途 |
| --- | --- |
| [setup.md](setup.md) | 本地配置、设置、数据库重置、运行服务器 |
| [testing.md](testing.md) | 测试布局、fixtures、编写和运行测试 |
| [ci.md](ci.md) | GitHub Actions、pre-commit、PostgreSQL 任务、故障排查 |
| [type-safety.md](type-safety.md) | mypy/django-stubs 约定与常见修复 |
| [migrations.md](migrations.md) | 迁移重置策略、审查清单、数据迁移 |
| [i18n.md](i18n.md) | 支持的语言、翻译流程与字符串策略 |
| [maintenance.md](maintenance.md) | 维护命令、系统账号与 MediaWiki 脚本映射 |

## 基本规则

1. 后端优先：服务拥有写入行为；视图和序列化器保持轻薄。
2. 每次写入都是原子的，并在服务层进行权限检查。
3. 修订不可变；投影（标题、分类）可重建。
4. 文档是强制性的：更新 `docs/` 中对应的文件，并为公共函数添加文档字符串
   （见 `docs/index.md`）。
5. CI 必须通过：`ruff`、`black --check`、`mypy`、Django 检查、迁移漂移和
   `pytest`。
