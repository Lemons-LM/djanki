# 类型安全

项目使用 mypy 以及 django-stubs 和 djangorestframework-stubs。CI 运行：

```bash
uv run mypy apps config
```

配置位于 `pyproject.toml` 的 `[tool.mypy]` 和 `[tool.django-stubs]` 中。

## 约定

1. 对使用现代联合类型或前向引用的新模块，添加 `from __future__ import annotations`。
2. 为每个公共服务签名添加注解，包括返回类型：
   ```python
   def block_user(*, target, blocked_by, reason: str = "", expires_at=None) -> Block:
   ```
3. 在可行时优先使用具体模型类型而非 `Any`。对于会产生循环的跨应用模型导入，
   使用 `TYPE_CHECKING`：
   ```python
   from typing import TYPE_CHECKING
   if TYPE_CHECKING:
       from apps.user.models import WikiUser
   ```
4. 使用 Django 字符串外键引用（`"core.Page"`、`settings.AUTH_USER_MODEL`），
   而不是在模块导入时导入另一个应用的模型。
5. 不要宽泛地静默错误。定向 ignore 必须包含错误码和原因：
   ```python
   value = external_library()  # type: ignore[no-untyped-call]  # untyped dependency
   ```
6. 保持 `None` 显式。模型指针字段如 `Page.current_revision`、
   `Revision.parent_revision` 和 `Revision.author` 可为空；在使用前用局部变量缩小范围。

## 常见修复

### 可选模型指针

```python
revision = page.current_revision
if revision is None:
    raise RevisionStateError("The page has no current revision")
state = get_revision_state(revision)
```

### Paginator 返回 Optional

`PageNumberPagination.paginate_queryset()` 是 `list[T] | None`：

```python
blocks: list[Block] = paginator.paginate_queryset(queryset, request, view=self) or []
```

### 设置模块的星号导入

`config/settings/dev.py` 和 `test.py` 使用 `from .base import *  # noqa: F403`。
重新导出的设置需要在 `base.py` 中显式类型，例如
`ALLOWED_HOSTS: list[str] = []`。生产设置必须使用
`os.environ["NAME"]` 读取必需值，以便类型为 `str` 且启动快速失败。

### `.data` 不是普通的 list/dict

DRF 序列化器的 `.data` 是 `ReturnList`/`ReturnDict`。如果函数承诺返回普通
列表，请转换它：`return list(serializer.data)`。

## 第三方类型

- Django 类型来自 `django-stubs`；插件必须保持在
  `[tool.mypy].plugins` 中配置。
- DRF 类型来自 `djangorestframework-stubs`。
- 对于无类型依赖，先寻找 stubs 包；否则使用带注释的定向 ignore，而不是全局
  `ignore_missing_imports` 逃生口（配置目前为缺失包设置了它，但有类型的包不应被
  静默忽略）。

## 为旧代码添加类型

逐模块进行：从 `apps/core/services`、`apps/core/permissions.py`、
`apps/user/services`、`apps/property/services` 开始，然后是 API 序列化器/视图。
每完成一个模块后运行 mypy。不要为了让单个文件通过而弱化全局配置；
修复类型或添加定向 ignore。
