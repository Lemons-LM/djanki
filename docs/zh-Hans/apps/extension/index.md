# Extension 应用

`apps.extension.hooks` 暴露由 `apps.core.hooks` 支撑的同步注册 API。在应用启动期间注册处理程序；使用相同名称重复注册会替换先前的处理程序。钩子异常会向外传播，因此在领域事务内调用时会回滚，而不是静默丢失副作用。

## 范围

- 支持的事件钩子为 `page.created`、`page.edited`、`page.moved`、`page.deleted`、`page.restored`、`page.protected`、`user.blocked`、`user.unblocked`、`file.uploaded` 和 `file.moved`；`operation` 接收对应的规范化事件载荷。
- 扩展在启动时通过 `AppConfig.ready` 声明处理程序；运行时代码不会 monkey-patch 领域服务。

## 接口

- `register_hook(hook_name, registration_name, callable)`，带有显式且稳定的允许钩子点集合。
- 除非另有说明，钩子在调用者的事务内同步运行；抛异常的钩子会使操作失败（与投影语义一致）。

## 非目标

- 不进行动态代码加载（没有部署就不安装运行时扩展）。
- 不通过钩子更改访问控制；权限仍保留在 `apps.core.permissions`。
- v1 中没有事件总线 / 异步队列。
