# ADR 0020：类型化钩子契约与插件宿主

- **状态：** 已接受
- **日期：** 2026-12-06

## 背景

最初的扩展机制是从钩子名称到 `callable(**kwargs)` 的全局字典。它足以服务树内观察者，
但没有声明式契约、顺序、值转换，也无法安装树外插件。每个实现接收无类型的
关键字包；钩子名或参数拼写错误只能在运行时发现，甚至完全发现不了。

照搬 MediaWiki 式的 `$wgHooks` 会重复这些问题。Django signals 也不适合：它们全局、
按字符串命名、无序且只有副作用，接收者无法改变值。

## 决策

版本化契约本身见 [hooks-v1](../../contracts/hooks-v1.md)。

### 契约位于 `common/hooks.py`

注册表语言中立且不导入任何 `apps.*`。`HookSpec` 声明：

- `name` 与 `kind`（`action`、`filter`、`first`）；
- 处理程序必须接受的关键字参数；
- `error_policy`（默认 `propagate`，观察者可用 `isolate`）；
- 供 `manage.py plugins --hooks` 使用的说明。

注册时校验可调用对象签名，缺参数在启动时失败，而不是在事务内失败。

### action、filter 与 first

- `emit(name, **context)` 按优先级执行 action 处理程序。异常向外传播，保持“写入事务
  内的钩子会使写入回滚”的既有保证。
- `apply_filters(name, value, **context)` 让值穿过处理程序；每个处理程序返回替换值，
  或返回 `None` 表示不变。
- `first_result(name, **context)` 在第一个非 `None` 结果处停止。

优先级是整数，小者先执行。相同优先级保持注册顺序，替换注册保持原位置，因此重复调用
`AppConfig.ready()` 是确定性的。`isolate` 记录日志并继续。

### 插件是清单而不是散落可调用对象

插件继承 `apps.extension.plugins.Plugin`：

```python
class AuditPlugin(Plugin):
    name = "acme.audit"
    version = "1.0.0"
    requires = ("acme.core",)

    def setup(self, api):
        api.register("page.edited", self.record, name="audit.edit", priority=50)

    @hookimpl("interface.text", priority=10)
    def decorate(self, value, **_):
        return value
```

`PluginAPI.register` 默认以插件名命名实现；`api.implementing(self)` 注册带
`@hookimpl` 的方法。`requires` 列出其他插件；setup 按拓扑序执行，缺失、被禁用或循环
依赖会使启动失败（`DJANKI_PLUGIN_STRICT`，默认开启）。

### 三条加载路径，一个注册表

- Django 应用在 `AppConfig.ready()` 中调用 API。
- `DJANKI_PLUGINS` 列出 `module:PluginClass` 或 `module:setup` 目标。
- 已安装包发布 `djanki.plugins` entry point 组（`DJANKI_PLUGIN_ENTRY_POINTS`，默认开启）。

`DJANKI_PLUGIN_DISABLED` 按清单名跳过插件。`manage.py plugins [--json] [--hooks]
[--check]` 是内省入口；`--check` 在插件被禁用或失败时失败。

### 内置过滤点

首批实际过滤点：

- `interface.text`：解析后的界面文本（gettext/覆盖之后）；
- `render.html`：渲染后的文章 HTML（parse/render 之后）；
- `search.query`：后端执行前的用户查询。

这证明过滤路径可用，同时不引入第二套事件总线。这些过滤同步运行，异常传播。

### 兼容性

`apps.core.hooks.register_hook`、`dispatch_hook`、`registered_hooks`、
`unregister_hook` 与 `emit_operation` 保留，并以 `legacy` 插件标签委托给类型化注册表。
现有树内观察者（`user.autoconfirm`、`user.watch`、`special.operation_log`）无需修改。

## 后果

- 钩子错误在启动时失败；顺序显式；值可以被转换而不只是被观察。
- 插件是普通 Python 部署代码。没有沙箱，也没有运行时安装不可信代码。
- 注册表是进程内的。跨进程持久通知仍由事务性 outbox 负责；钩子不是消息队列。
- 插件可以为任何已声明契约注册处理程序，应用也可以在导入时添加自己的契约。
- 旧代码继续工作；新代码有清晰的类型化界面。

## 被否决的备选方案

- **Django signals。** 无序、只有副作用、不能传值、没有契约校验。
- **依赖 `pluggy`。** 所需子集很小；再引入一个插件框架会增加依赖和同概念的第二套词汇。
- **v1 中的异步事件总线。** 核心写入是同步事务，outbox 已覆盖持久投递；进程内总线只会
  增加失败模式而没有消费者。
- **动态加载用户提供的代码。** 信任任意上传的 Python 是项目不承担的安全边界。

## 后续工作

- 一个树外示例插件包与 entry point 集成测试。
- 为自愿观察者提供逐实现隔离覆盖。
- 面向界面管理员的只读钩子/插件诊断端点。
