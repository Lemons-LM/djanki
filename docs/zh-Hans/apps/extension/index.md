# Extension 应用

`apps.extension` 是插件宿主。它建立在 `common/hooks.py` 的语言中立钩子契约之上；
版本化契约见 [hooks-v1](../../contracts/hooks-v1.md)，设计见
[ADR 0020](../../arch/decisions/0020-typed-hooks-and-plugin-host.md)。

## 钩子契约

`HookSpec` 声明名称、类型、处理程序接受的参数、错误策略与说明。共有三类：

- **action**：副作用；`hook_registry.emit(name, **context)` 按优先级（数字小者先）
  执行。默认异常向外传播，因此在写入事务内运行的钩子会使写入回滚。
- **filter**：值转换；`apply_filters(name, value, **context)` 串联处理程序，返回
  `None` 表示保持原值。
- **first**：第一个非 `None` 结果胜出。

内置 action 契约覆盖领域生命周期：`page.created`、`page.edited`、`page.moved`、
`page.deleted`、`page.restored`、`page.protected`、`page.patrolled`、
`user.blocked`、`user.unblocked`、`user.rights_changed`、`file.uploaded`、
`file.moved`、`interface.message_saved` 以及规范化的 `operation` 事件。内置 filter
为 `interface.text`、`render.html` 与 `search.query`。

注册时会校验可调用对象的签名，缺参数会在启动时失败。注册名稳定；替换同名注册会
保持其在同优先级中的位置，因此 `AppConfig.ready()` 可以重复运行。

## 编写插件

```python
from apps.extension.plugins import Plugin, hookimpl


class AuditPlugin(Plugin):
    name = "acme.audit"
    version = "1.0.0"
    description = "把编辑写入外部审计日志。"
    requires = ("acme.core",)

    def setup(self, api):
        api.register("page.edited", self.record, name="audit.edit", priority=50)

    @hookimpl("interface.text", priority=10)
    def decorate(self, value, **_):
        return value

    def record(self, **event):
        ...
```

`PluginAPI.register` 默认以插件名标记实现；`api.implementing(self)` 会注册所有带
`@hookimpl` 的方法。

## 加载

三种路径汇聚到同一个注册表：

1. Django 应用在自己的 `AppConfig.ready()` 中调用 `api.register(...)`；
2. `DJANKI_PLUGINS` 列出 `module:PluginClass` 或 `module:setup` 目标；
3. 已安装的包发布 `djanki.plugins` entry point 组。

设置：

| 设置 | 默认值 | 含义 |
| --- | --- | --- |
| `DJANKI_PLUGINS` | 空 | 启动时加载的逗号分隔点分目标 |
| `DJANKI_PLUGIN_DISABLED` | 空 | 按清单名跳过 |
| `DJANKI_PLUGIN_ENTRY_POINTS` | 开 | 发现 `djanki.plugins` entry point 组 |
| `DJANKI_PLUGIN_STRICT` | 开 | 导入、排序或 setup 失败时启动失败 |

`requires` 列出其他插件；setup 顺序为拓扑序，缺失、被禁用或循环依赖都是错误。

## 内省

```bash
uv run python manage.py plugins
uv run python manage.py plugins --hooks
uv run python manage.py plugins --json
uv run python manage.py plugins --check
```

`--check` 在任意插件被禁用或失败时以非零状态退出。

## 兼容性

`apps.extension.hooks` 重新导出 `apps.core.hooks` 的旧 API（`register_hook`、
`dispatch_hook`、`registered_hooks`、`unregister_hook`、`emit_operation`），以
`legacy` 插件标签委托给类型化注册表。现有 `user.autoconfirm`、`user.watch` 与
`special.operation_log` 观察者无需修改。新代码应使用插件 API。

## 范围与非目标

- 插件是受信任的部署代码。没有沙箱、运行时安装或动态加载用户提供的 Python。
- 钩子是进程内同步的。跨进程持久投递仍由事务性 outbox 负责
  （[events-v1](../../contracts/events-v1.md)）。
- 钩子不改变访问控制；权限仍在 `apps.core.permissions`。
