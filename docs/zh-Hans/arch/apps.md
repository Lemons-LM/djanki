这是项目关于 Django 应用的架构文档。

项目全部架构文档请前往[架构文档索引](index.md)。

全部文档请前往[全部文档索引](../index.md)。

应用文档请前往[应用文档索引](../apps/index.md)。

警告：如果你编写代码，必须在 [docs 文件夹](..) 中对应的具体文档文件里撰写架构说明，并为函数编写 docstring！！！

## 应用
项目包含以下应用：
- [api](../../apps/api) \([文档](../apps/api/index.md)\)：用于 API 相关功能。（REST API、MediaWiki API 兼容层）
- [core](../../apps/core) \([文档](../apps/core/index.md)\)：页面存储、修订、槽位、标题、重定向、结构化保护、权限与路由服务。
- [extension](../../apps/extension) \([文档](../apps/extension/index.md)\)：类型化钩子契约、插件清单、entry point 发现与内省。
- [file](../../apps/file) \([文档](../apps/file/index.md)\)：文件元数据、上传/下载、权限、移动事件与文件使用投影。
- [interface](../../apps/interface) \([文档](../apps/interface/index.md)\)：MediaWiki 命名空间界面消息、站点 CSS/JS 与 AllMessages 目录。
- [parser](../../apps/parser) \([文档](../apps/parser/index.md)\)：在核心解析器边界注册的 Wikitext 与 Markdown 事实提取/渲染引擎；Rust 服务实现了 parse、render 与 markdown-parser 契约。
- [property](../../apps/property) \([文档](../apps/property/index.md)\)：由核心 properties 槽位派生的类别绑定投影，以及重建服务。
- [search](../../apps/search) \([文档](../apps/search/index.md)\)：数据库搜索投影，以及搜索契约背后的 Rust 搜索服务。
- [special](../../apps/special) \([文档](../apps/special/index.md)\)：操作日志、声明式 `/special/` 列表、维护操作以及只读特殊页面视图。
- [user](../../apps/user) \([文档](../apps/user/index.md)\)：用户、用户组、权限、封禁历史、登录/登出。
- [webui](../../apps/webui) \([文档](../apps/webui/index.md)\)：用于 Web UI 相关功能。向通过网页浏览器访问的用户呈现页面。

## 语言边界

应用是当前的进程内模块化单体。它们同时也是未来组件的接缝：只有当组件处于版本化契约、
单一数据所有权和一致性测试套件之后，才可以用其他语言的服务替换它。解析与搜索以 Rust 为先；
无状态读取/网关层可以使用 Go。参见
[ADR 0014](decisions/0014-replaceable-components-and-language-neutrality.md) 与
[组件](components.md)。

## 架构决策

关于统一修订模型、全局 revid、标题绑定、规范化、权限所有权、DRF API 与迁移重置，请参见
[ADR 索引](decisions/index.md)。
