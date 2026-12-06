# ADR 0019：MediaWiki 命名空间中的界面消息

- **状态：** 已接受
- **日期：** 2026-12-06

## 背景

Djanki 一直使用 Django gettext 管理界面字符串，但站点运营者若不修改模板并重新部署，
就无法改写标签、帮助文本或错误信息。MediaWiki 用 `MediaWiki:` 命名空间解决此问题：
每个消息键一个页面、语言子页面以及 `editinterface` 权限。仓库已保留命名空间 8，并在
`base.html` 中留下了此接缝的注释。

需求不仅是标签：几乎任何界面文本都应可在 wiki 中编辑，包括站点样式表与脚本。同时
现有 i18n 设计必须继续工作：目录翻译、语言切换与英文源字符串都已发布。

## 决策

### 默认以英文源文本作为键

`{% ui "Edit" %}` 既是查找键也是英文默认值。原有 `{% translate "Edit" %}` 已机械
转换，因此 gettext msgid 与现有目录条目仍然匹配。新代码可使用稳定点分键并显式给出
默认值：

```django
{% ui "page.edit" "Edit" %}
{% ui "revision.label" "Revision %(rev)s" rev=revision.pk %}
```

`apps/interface/contracts/messages.json` 是字面量键的生成目录。
`manage.py extract_interface_messages` 重新生成；`--check` 在模板新增键但目录未更新
时使 CI 失败。

### 以页面而不是设置表存储

消息覆盖是命名空间 8 页面的主槽位文本：

- `MediaWiki:<key>` 是与语言无关的站点默认值；
- `MediaWiki:<key>/<language>` 覆盖单一语言。

因为这些是普通页面，历史、差异、监视列表、巡查、保护与操作日志都无需第二套编辑系统。
`InterfaceMessage` 是以 `(key, language)` 为键的可重建投影，由核心投影注册表在修订
事务内同步，删除/恢复时释放或重建。使用
`manage.py rebuild_interface_messages [--check]` 重建。

### 解析顺序

1. 精确语言页面（`zh-hans`）；
2. 基础语言（`zh`）与配置中的语言变体；
3. 与语言无关的站点页面；
4. 显式默认值、生成的注册表默认值或键本身；
5. 该英文默认值的 Django gettext 翻译。

参数同时接受 Django 的 `%(name)s` 与 MediaWiki 的 `$1`/`$name`。`interface.text`
是过滤钩子，插件可以在解析后处理值。

### 权限

命名空间 8 是代码式内容。对于该命名空间中的任何页面，`can(user, action, page)` 除
动作权限外还要求 `core.edit_interface`；`create_page` 在页面行存在前检查。
`interface-admin` 组增加 `core.read`、`core.edit_page` 与 `core.move_page`，使其成员
能够真正编辑界面页面。`Special:AllMessages` 为持有该权限者列出键、默认值、当前覆盖
与编辑/创建链接。

### 站点资源

`MediaWiki:Common.css` 与 `MediaWiki:Common.js` 分别注入为 head 中的 `<style>` 与
body 末尾的 `<script>`。它们与语言无关、不转义且受信任：只有界面管理员可以写入。
`MediaWiki:Sidebar` 与小工具注册不属于本决策。

### 搜索与渲染

界面页面是配置而不是文章：搜索投影跳过命名空间 8，查询也排除它。渲染后的文章 HTML
在解析/渲染契约之后经过 `render.html` 过滤钩子，插件可以包装或注解输出，而无需替换
引擎。

## 后果

- 运营者无需部署即可按语言修改几乎每个模板字符串，并有完整修订历史。
- 默认路径仍是 gettext；空数据库的行为与之前完全一致。
- 每次写入递增一个缓存代际。读者使用进程内缓存并以 60 秒为兜底，因此其他 worker
  可能短暂滞后。
- 5 个复数 `{% blocktranslate %}` 字符串暂时仍只走 gettext；复数与语法性别覆盖需要
  先确定消息语法。
- 界面页面不能被搜索、feed 或文章计数当作内容；这些排除是显式的。
- 站点 CSS/JS 是有意的脚本注入面。权限门是安全边界；内容不做净化。

## 被否决的备选方案

- **带管理表单的数据库设置表。** 丢失页面历史、差异、监视列表与保护，并重复页面系统。
- **对每个响应做正则或 DOM 后处理。** 脆弱、缓慢且无法区分不同标签。
- **用数据库消息存储替代 gettext。** 破坏现有目录与标准 Django 翻译工作流。
- **只把 CSS/JS 放进消息投影。** 页面修订才是有用的审计轨迹；投影是索引而非事实来源。

## 后续工作

- 复数/上下文消息语法（`{{PLURAL:...}}` 或 ICU MessageFormat）。
- `MediaWiki:Sidebar` 解析器与基于站点资源的小工具注册表。
- 多 worker 部署通过共享缓存后端失效；当前 60 秒 TTL 限制滞后。
