# 为设计系统做贡献

系统是一个带级联层的样式表、一个 token 块，以及使用它们的模板。当代码、参考文档和
测试三者一致时，改动才算完成。本页是检查清单；详细参考见 [tokens.md](tokens.md) 和
[components.md](components.md)。

## 判断这是哪类改动

| 改动是… | 放在… |
| --- | --- |
| 多个组件共用的颜色、尺寸、圆角、时长、层级或阴影 | `@layer tokens` 中的 token，记录在 `tokens.md`。 |
| 有自己标记和状态的可复用界面片段 | `@layer components` 中的组件，记录在 `components.md`。 |
| 只使用一次、不承载可复用含义的调整 | 组件规则或工具类；不要新增 token。 |
| 纯布局包装（框架、列、网格） | `@layer layout`。 |
| 跨组件使用的小助手（隐藏文字、柔和墨色、数字对齐） | `@layer utilities`。 |
| 仅文案 | 模板，遵循下方文案检查清单。 |

不要为只使用一次的值新增 token，也不要硬编码 token 已覆盖的值。如果组件需要新的语义
角色（第五种状态、新的表面），把角色加入两种模式，并记录其对比度。

## 命名

- `block__element--modifier`，全小写、连字符：`.paragraph__summary`、
  `.button--primary`、`.list__item--stacked`。
- 不是变体的状态用 `is-*`：`.is-positive`、`.is-watched`。
- 用 ARIA 表达含义，而不仅用于样式：`aria-current="page"`、`aria-invalid="true"`、
  `disabled`。平台提供属性时，直接对属性写样式。
- 不用 ID 做样式。ID 用于 `aria-labelledby`、`for`/`id` 配对和 `scroll-margin`
  目标。

## 层

`@layer reset, tokens, base, layout, components, utilities;` 是顺序。新规则放进负责
其职责的层；后面的层胜出，所以组件永远不需要用 `!important` 压过基础元素规则。打印
覆盖放在现有打印块中，改 token，而不是改组件。

## 必需状态

组件完成前，检查它可能处于的每个状态：

- 默认、悬停、`:focus-visible`、`:active`；
- 组件可禁用时的 `:disabled` / `[aria-disabled="true"]`；
- 错误（`[aria-invalid="true"]`、`.input--error` 或 `.field:has(.errorlist)`）；
- 表示视图或目的地时的选中/当前（`aria-current`）；
- 深色模式（角色 token 应让它自动成立）；
- 任何动效的 `prefers-reduced-motion: reduce`；
- 文章中出现的任何内容的打印；
- 页面网格中任何内容的窄宽度（40rem）和大纲断点（72rem）。

如果某个状态是契约而不是应用当前会产生的东西（例如 `disabled`），在文档中说明，不要
暗示它已在使用。

## 文案检查清单

默认删除文字。一句话只有在以下情况才保留：

1. 说明读者行动前必须知道的后果或前提；
2. 是对刚刚发生之事的反馈；
3. 是标签、表头、动作名、分页方向、计数或时间戳；
4. 定义表格或列表的范围，而标题无法说明。

绝不删除表单标签、可访问名称、错误信息，或危险/不可逆操作的警告（删除、隐藏、封禁、
保护、移动/交换、永久版本变更、邮箱地址变更）。可选细节放在 info 披露
（`webui/_info.html`）后面，而不是常驻帮助段落。

删除文案后，应用首次使用者测试：在那个屏幕上，新读者能看出下一步点哪里、会发生什么。
如果看不出，保留后果说明。

## 一个实心操作

每个表单一个实心操作。有多个独立表单的页面可以每个表单一个，但只有页面自己的主操作
读起来是下一步；次要表单提交使用 `.button--quiet`。重复的逐行保存如果是同一个动作，
可以保留实心，因为它们是同一动作的重复，而不是竞争动作。选中的标签使用
`aria-current="page"`，绝不用 `button--primary`。

## 文档义务

`docs/index.md` 规定文档是强制的。系统改动需要更新：

- `tokens.md`：新增或修改的 token（值、两种模式、对比度、用途）；
- `components.md`：新组件、类、状态或骨架；
- `accessibility.md`：焦点、对比度、命中区、动效或可访问模式的改动；
- 本页：规则本身的改动；
- `index.md`：理由、布局或文案原则的改动。

同时更新对应的 `docs/zh-Hans/apps/webui/design/` 页面。翻译中保持 token 名、类名、
十六进制值和对比度数字不变。

## 测试与检查

样式表没有单元测试框架；现有测试套件是回归门禁。提交系统改动前运行：

```bash
uv run pytest apps/webui -q
uv run python manage.py check
uv run python manage.py extract_interface_messages --check   # 如果 {% ui %} key 变了
```

Token 改动后，重新运行对比度脚本，并更新 `tokens.md` 和 `accessibility.md` 中的数字。
模板文案改动后，运行消息提取（不带 `--check`），重新生成
`apps/interface/contracts/messages.json`。链接或文件移动后，扫描 `docs/apps`、
`docs/routes` 和 `docs/zh-Hans`。

## 审阅清单

- 改动使用 token；没有新的原始颜色、圆角、高度、时长或层级。
- 上述每个状态都已覆盖，或明确记录为契约。
- 两种模式下每个角色/表面组合的对比度仍 ≥4.5:1。
- 命中区：控件 36px，主按钮/输入框 40px，行内链接 24px。
- 没有新增帮助文案；标签、名称、错误和危险警告仍在。
- 组件有文档：用途、类 API、骨架和状态。
- 同一批页面的 zh-Hans 镜像已更新。
- 完整测试套件和 `manage.py check` 通过。
- 没有向 `djanki.js` 添加东西；页面在无它时仍可用。
- 除了 `--shadow-panel` 没有卡片、渐变、图标字体或阴影。

## 废弃类

删除规则、删除所有模板使用、从 `components.md` 删除，并在提交信息中说明替代方案。
除非 MediaWiki 命名空间站点样式表可能仍引用它，否则不要留下别名；如果可能，记录别名
和将移除它的版本。
