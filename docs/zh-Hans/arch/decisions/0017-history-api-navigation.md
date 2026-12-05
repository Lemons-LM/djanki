# ADR 0017：在服务端渲染页面之上的 History API 导航

状态：已接受（2026-12-05）

## 背景

Web UI 是服务端渲染的 Django 模板：一个 URL、一个文档、一次渲染。
读者要求单页导航——点击后替换内容区域
而不加载整个文档，用 `pushState`/`popstate` 保持地址栏和
后退按钮诚实。

实现这一点的朴素方式是客户端应用：Django 返回一个外壳和
JSON，浏览器渲染一切。那会丢弃项目
已经依赖的三样东西：爬虫和链接预览读取 HTML；没有
JavaScript 的读者读取 HTML；现有测试套件对 HTML 做断言。ADR 0014 也将
渲染路径视为契约（`render-v1`），而 JSON 外壳会把
表现层推过项目有意保持在服务端的边界。

还有第二个更小的需求：站点最终必须能够定制
自己的 CSS、JS 和导航（MediaWiki `MediaWiki:Common.css`、
`MediaWiki:Gadget-*.css/js` 和 `MediaWiki:Sidebar` 的对应物）。无论选择何种机制，
都必须为这些资产留出空间，而无需重新架构外壳。

## 决策

保留一套模板和一条渲染路径。添加一种请求模式，而不是第二个
应用。

- **片段请求模式。** 带有 `X-Djanki-Fragment: 1` 的请求用
  `webui/_fragment.html` 作为基础模板渲染相同的页面模板，而不是 `webui/base.html`。
  基础模板由 `apps.webui.context_processors.fragment_base` 选择，因此页面
  模板扩展 `base_template|default:"webui/base.html"` 并在两种情况下填充相同的块。
  没有第二个视图、没有片段路由、没有平行序列化器。
- **渐进增强。** `djanki.js` 只拦截符合条件的同源 GET 链接
  点击。它以片段模式获取目标 URL，验证响应
  为同源且为 HTML，替换 `#content`，更新 `document.title`，推入
  最终 URL（在任何重定向之后），移动焦点，并宣布新标题。`popstate`
  重放获取而不推入。任何失败都回退到普通导航。
- **表单保持普通。** POST 提交导致整页加载。结果是
  重定向到文档，而重定向是浏览器的职责。
- **外壳拥有扩展接缝。** `base.html` 暴露 `{% block site_styles %}`、
  `{% block site_scripts %}` 和 `{% block head_extra %}` 用于站点级和
  小工具级资产，导航是一个片段（`webui/_site_nav.html`），渲染到
  桌面侧边栏和页头菜单中。一个站点可编辑的侧边栏替换该片段的内容；
  网格、断点和 `aria-current` 处理保持不变。

## 后果

- 读者获得客户端导航；爬虫、无 JS 读者和测试套件保留
  他们已经理解的完整文档。
- 模板层保持单一：一个页面模板服务两种模式，因此 UI 变更
  不会只落在一种模式而错过另一种。
- 片段响应的服务端成本与完整响应相同，减去布局。如果之后添加缓存，
  可以将它们视为同一资源，使用 `Vary: X-Djanki-Fragment`
  头。
- 客户端必须处理：重定向（推入最终 URL）、非 HTML 和跨源
  响应（回退）、页内锚点（留给浏览器）以及焦点/播报
  以支持无障碍。这些在 `apps/webui/static/webui/djanki.js` 中覆盖。
- 未来的站点资产或小工具功能有一个声明的插入点，而无需
  重写外壳。

## 被否决的方案

- **基于 JSON API 的客户端渲染 SPA。** 破坏爬虫、无 JS 读者和
  服务端渲染测试套件；在 Python 和 JavaScript 之间重复表现层。
- **第二套“部分”路由。** 重复路由表和模板；
  片段头让一个 URL 服务两种形态。
- **Turbo/htmx 式的整体 body 替换。** 鼓励逐片段端点，并使
  无障碍焦点行为比显式替换更难推理。
- **不做单页导航。** 它就是需求；本 ADR 记录了如何在不放弃服务端渲染的情况下
  满足它。

## 后续工作

- 引入 CDN 时的 `Vary: X-Djanki-Fragment` 和缓存头。
- 小工具注册表和 `MediaWiki` 命名空间渲染，用于 `Common.css`/`Common.js`。
- 来自等价于 `MediaWiki:Sidebar` 的页面的站点可编辑侧边栏内容。
