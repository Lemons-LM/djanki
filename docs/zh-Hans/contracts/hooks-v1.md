# Hooks v1

- **状态：** 稳定
- **版本：** 1
- **所有者：** `common/hooks.py`（注册表）、`apps/extension`（插件宿主）
- **一致性测试：** `apps/extension/tests.py`

Hooks v1 是领域、Web UI 与插件之间的进程内扩展契约。它刻意不是 HTTP 契约，也不是
持久事件总线：处理程序在调用者的事务或渲染路径中同步运行。跨进程持久投递使用 outbox
契约（[events-v1](events-v1.md)）。

## 钩子规格

契约是 `HookSpec`：

| 字段 | 含义 |
| --- | --- |
| `name` | 稳定的点分标识，例如 `page.edited` |
| `kind` | `action`、`filter` 或 `first` |
| `parameters` | 每个 action 处理程序必须接受的关键字名 |
| `error_policy` | `propagate`（默认）或 `isolate` |
| `description` | 供 `manage.py plugins --hooks` 显示的人类可读说明 |

应用可以在导入时添加规格。内置 action 规格为 `operation`、`page.*`、`user.*`、
`file.*` 与 `interface.message_saved`；内置 filter 为 `interface.text`、
`render.html` 与 `search.query`。

## 调用语义

### Action

```python
hook_registry.emit("page.edited", event="page.edited", ...)
```

处理程序接收声明的关键字且不返回值。它们按优先级升序运行；相同优先级保持注册顺序。
抛异常的处理程序默认向外传播，从而回滚周围领域事务；`isolate` 规格记录日志并继续。

### Filter

```python
new_value = hook_registry.apply_filters(
    "interface.text", value, key="Edit", language="en", params={}
)
```

第一个位置参数是当前值；处理程序返回替换值，或返回 `None` 表示不变。最终值返回给
调用者。

### First result

```python
answer = hook_registry.first_result("extension.lookup", **context)
```

处理程序返回值或 `None`；第一个非 `None` 结果胜出，后续处理程序被跳过。

## 注册规则

- 注册名在规格内稳定且唯一。替换同名注册会保持其在同优先级中的位置。
- 注册时校验可调用对象签名与规格的 `parameters`；处理程序必须接受每个关键字，或
  声明 `**kwargs`。
- 未知规格名抛出 `UnknownHookError`。
- 注册表是进程内的，在启动时填充，不持久化，也不在 worker 之间共享。

## 插件清单

插件实现清单形状：

```python
class Plugin:
    name: str
    version: str
    description: str
    requires: tuple[str, ...]
    def setup(self, api: PluginAPI) -> None: ...
```

`PluginAPI.register(spec, callback, name=None, priority=0)` 是唯一必需的注册接口；
`PluginAPI.implementing(obj)` 注册带 `@hookimpl` 的方法。`requires` 是插件名列表，
setup 按拓扑序执行。

## 加载路径

1. Django `AppConfig.ready()` 直接调用 API。
2. `DJANKI_PLUGINS` 列出 `module:PluginClass` 或 `module:setup`。
3. 已安装包发布 `djanki.plugins` entry point 组。

`DJANKI_PLUGIN_DISABLED` 按清单名跳过，`DJANKI_PLUGIN_ENTRY_POINTS` 开关发现，
`DJANKI_PLUGIN_STRICT`（默认开启）使导入、排序或 setup 失败成为致命错误。

## 兼容性

`apps.core.hooks.register_hook`、`dispatch_hook`、`registered_hooks`、
`unregister_hook` 与 `emit_operation` 是版本 1 兼容 API。它们以 `legacy` 插件标签和
默认优先级委托给同一注册表。

## 一致性

`apps/extension/tests.py` 覆盖：

- 优先级顺序、替换位置与 `@hookimpl` 注册；
- 依赖顺序、缺失依赖与严格 setup 失败；
- 签名校验与隔离失败；
- filter 的 `None` 语义、搜索查询改写与 HTML 后处理；
- entry point 发现、`plugins` 命令与 JSON 诊断。

生成的界面消息注册表由 `apps/interface/tests/test_messages.py` 与
`extract_interface_messages --check` 单独检查。
