# 设计 token

> 2026-12-07 重设计更新了部分令牌（`--reading` 72ch、`--shell` 86rem、`--sidebar` 14rem、`--control-h` 2.5rem、`--surface-2/3`、品牌令牌）。以英文版为准：
> [tokens.md](../../../../apps/webui/design/tokens.md) · [accessibility.md](../../../../apps/webui/design/accessibility.md)

界面允许使用的所有数值。Token 位于
`apps/webui/static/webui/djanki.css` 顶部的 `@layer tokens`；组件需要颜色、尺寸、时长
或层级时，应使用这里的值，而不是自己发明一个。

浅色值声明在 `:root`。深色模式在 `prefers-color-scheme: dark` 下只重新定义**角色**，
所以组件不需要深色分支。`color-mix()` 边框会按模式自行解析。打印重新定义
纸面/墨色/线条角色并隐藏外壳；它不增加组件规则。

## 颜色

### 表面与文字

| Token | 浅色 | 深色 | 角色 |
| --- | --- | --- | --- |
| `--paper` | `#f4f4ee` | `#141613` | 页面背景。淡鼠尾草灰纸面，刻意不用奶油色。 |
| `--surface` | `#fbfbf6` | `#1b1e1a` | 输入框、面板、菜单、info 面板。比纸面高一阶。 |
| `--surface-sunken` | `#ecece4` | `#101210` | 代码、diff 片段、禁用字段。 |
| `--ink` | `#1a1d19` | `#e7e9e1` | 正文和标题。绿黑色，不是中性黑。 |
| `--ink-2` | `#565b54` | `#a9afa6` | 次要文字：副标题、标签、通知。 |
| `--ink-3` | `#636961` | `#8a9188` | 三级文字：表头、时间戳、提示。在每个表面上都达到 AA。 |
| `--rule` | `#dddfd5` | `#2c302b` | 行与区块之间的细线。 |
| `--rule-2` | `#c7cabe` | `#3b4039` | 更强的线：输入框边框、表头、面板边框。 |
| `--selection` | `#d8dfe8` | `#2f3a4a` | 文本选择。 |
| `--row-hover` | `color-mix(in srgb, var(--ink) 3%, transparent)` | 同上 | 表格行悬停。 |

### 交互与语义

| Token | 浅色 | 深色 | 角色 |
| --- | --- | --- | --- |
| `--link` | `#22407a` | `#a6bbf0` | 链接和焦点环。靛蓝色，因为 wiki 链接是引用，不是品牌。 |
| `--link-visited` | `#5a3e72` | `#c2a9da` | 已访问链接。 |
| `--link-hover` | `#14284f` | `#cdd9f8` | 悬停链接。 |
| `--attention` | `#8a5310` | `#dea95e` | 锁、待处理提案、旧版本、警告。 |
| `--attention-wash` | `#f6ecda` | `#2a2318` | 注意 chip 和通知的背景。 |
| `--attention-border` | `color-mix(in srgb, var(--attention) 45%, transparent)` | 同上 | 注意 chip/按钮边框。通知保留实心前导线。 |
| `--danger` | `#8b2f2a` | `#e4918b` | 冲突、删除、缺失页面、错误。 |
| `--danger-wash` | `#f8e7e4` | `#2b1a19` | 危险 chip、通知和删除 diff 行的背景。 |
| `--danger-border` | `color-mix(in srgb, var(--danger) 40%, transparent)` | 同上 | 危险 chip/按钮边框。 |
| `--success` | `#2c6a4a` | `#86c3a2` | 干净合并、diff 新增、确认。 |
| `--success-wash` | `#e5f0e9` | `#17241d` | 成功 chip 和通知的背景。 |
| `--success-border` | `color-mix(in srgb, var(--success) 40%, transparent)` | 同上 | 成功 chip/按钮边框。 |

### 实测对比度

比值针对该角色实际会出现的表面：`--paper`、`--surface`、`--surface-sunken` 和三个
浅色底。所有文字角色在两种模式下、每个表面上都达到 WCAG AA（4.5:1）。完整矩阵见
[accessibility.md](accessibility.md)。

| 角色 | 浅色范围 | 深色范围 |
| --- | --- | --- |
| `--ink` | 14.22–16.40 | 12.68–15.36 |
| `--ink-2` | 5.81–6.70 | 6.93–8.40 |
| `--ink-3` | 4.71–5.43 | 4.80–5.81 |
| `--link` | 8.42–9.72 | 8.13–9.85 |
| `--link-visited` | 7.41–8.55 | 7.38–8.94 |
| `--attention` | 5.28–6.08 | 7.35–8.91 |
| `--danger` | 6.91–7.97 | 6.45–7.81 |
| `--success` | 5.37–6.19 | 7.65–9.27 |

线条是结构，不是文字：以 1px 绘制，不要求达到文字对比度。焦点由 `--link` 和 2px
轮廓承载，不只靠颜色。

## 字体

两套阶梯，刻意分开。界面/展示阶梯用于外壳和标题；正文阶梯用于文章内的标题。不要把
两者混用。

| Token | 字号 | 角色 |
| --- | --- | --- |
| `--text-xs` | `0.75rem`（12px） | 标签、时间戳、chip、表头。不设置小于此值的文字。 |
| `--text-sm` | `0.8125rem`（13px） | 界面文字、表格单元格、元数据。 |
| `--text-ui` | `0.9375rem`（15px） | 默认正文/界面字号。 |
| `--text-body` | `1.125rem`（18px） | 正文。 |
| `--text-h3` | `1.25rem`（20px） | 应用页面中的区块标题。 |
| `--text-h2` | `1.5rem`（24px） | 页面级次级标题。 |
| `--text-h1` | `clamp(1.875rem, 1.45rem + 1.7vw, 2.375rem)` | 页面标题。在 30px 到 38px 之间流式变化。 |
| `--prose-h1` | `1.5rem` | 文章正文内的 `h1`。 |
| `--prose-h2` | `1.35rem` | 文章正文内的 `h2`。 |
| `--prose-h3` | `1.15rem` | 文章正文内的 `h3`。 |
| `--prose-h4` | `1rem` | 文章正文内的 `h4`–`h6`。 |

| Token | 值 | 角色 |
| --- | --- | --- |
| `--lh-prose` | `1.72` | 正文行高。68ch 行宽下的衬线体需要这个空间。 |
| `--lh-ui` | `1.5` | 界面行高。 |
| `--lh-tight` | `1.2` | 展示标题行高。 |
| `--measure` | `68ch` | 阅读行宽。少于 80 个字符，符合排版指南。 |
| `--frame` | `76rem` | 页面最大框架。 |

字体族：

| Token | 字体栈 | 角色 |
| --- | --- | --- |
| `--font-prose` | `Literata`, `Songti SC`, `Source Han Serif SC`, `Noto Serif SC`, `Iowan Old Style`, Palatino, Georgia, serif | 文章正文和标题。Literata 自托管（OFL，latin + latin-ext）。 |
| `--font-ui` | `Schibsted Grotesk`, `PingFang SC`, `Hiragino Sans GB`, `Source Han Sans SC`, `Noto Sans SC`, `-apple-system`, `Segoe UI`, sans-serif | 外壳、表单、表格。自托管（OFL）。 |
| `--font-mono` | `ui-monospace`, `SF Mono`, `JetBrains Mono`, Menlo, Consolas, monospace | 源编辑器、diff、校验和。 |

中文文本会落到与角色匹配的 CJK 字体栈：衬线 CJK 配衬线拉丁，sans CJK 配
Schibsted。CJK 字体是系统字体，不自托管；完整子集会让页面体积暴涨。表格、计数和
时间戳中的数字使用 `font-variant-numeric: tabular-nums`，让列对齐。

## 间距

4px 阶梯，密集列表和细线分隔使用 2px 步进。

| Token | 值 | 用途 |
| --- | --- | --- |
| `--s0` | `0.125rem`（2px） | 导航树间隙、大纲间隙、密集列表节奏。 |
| `--s1` | `0.25rem` | 紧凑的行内间隙。 |
| `--s2` | `0.5rem` | 控件间隙、运行头内边距。 |
| `--s3` | `0.75rem` | 单元格内边距、表单间隙。 |
| `--s4` | `1rem` | 标准块间距。 |
| `--s5` | `1.5rem` | 区块间距。 |
| `--s6` | `2rem` | 大区块间距。 |
| `--s7` | `3rem` | 页面级分隔。 |
| `--s8` | `4.5rem` | 主区域底部内边距。 |

## 控件、圆角、容器

| Token | 值 | 用途 |
| --- | --- | --- |
| `--control-h` | `2.25rem`（36px） | 按钮、输入框、选择器、菜单摘要、语言控件的最低高度。 |
| `--control-h-lg` | `2.5rem`（40px） | 主按钮和输入框。 |
| `--control-pad-y` / `--control-pad-x` | `0.4rem` / `0.9rem` | 默认按钮几何。 |
| `--input-pad-y` / `--input-pad-x` | `0.5rem` / `0.65rem` | 输入框/选择器/textarea 几何。 |
| `--r-control` | `4px` | 控件、输入框和 chip。 |
| `--r-panel` | `8px` | 菜单面板、info 面板。 |
| `--header-h` | `3.5rem`（56px） | 吸顶页头高度。 |
| `--sidebar` | `12.5rem` | ≥80rem 时的导航列。 |
| `--margin-col` | `13.5rem` | ≥72rem 时的页边大纲列。 |
| `--margin-gap` | `2.5rem` | 正文列与大纲之间的间隙。 |
| `--editor-min-h` | `24rem` | 源 textarea 的工作高度。 |
| `--shadow-panel` | `0 10px 24px rgb(0 0 0 / 8%)` | 菜单和 info 面板唯一的阴影。 |

info 披露的圆形触发器是圆角阶梯的唯一例外：圆形是字形需要的形状，不是第三种圆角。

## 动效、焦点、层级

| Token | 值 | 用途 |
| --- | --- | --- |
| `--duration` | `120ms` | 唯一的交互动效时长。 |
| `--ease` | `cubic-bezier(0.2, 0, 0.2, 1)` | 唯一的缓动曲线。 |
| `--focus` | `2px solid var(--link)` | 焦点轮廓。 |
| `--focus-offset` | `2px` | 焦点轮廓偏移。 |
| `--z-header` | `20` | 吸顶页头和 info 面板。 |
| `--z-skip` | `100` | 跳转链接，位于一切之上。 |

没有页面加载动画，也没有滚动触发揭示。交互时只有颜色和边框变化，加上跳转链接进入
视图。`prefers-reduced-motion: reduce` 会把时长压到接近零。

## 深色模式

深色模式跟随 `prefers-color-scheme`。没有页内切换器，也不存储偏好。只有上面的颜色
角色变化；字体、间距、圆角、控件高度、动效和层级在两种模式下完全相同。组件绝不能
包含自己的深色分支。

## 打印

打印把 `--paper` 重定义为白色，`--ink` 为黑色，`--ink-2` 为 `#333`，`--rule` 为
`#ccc`。它隐藏页头、页边大纲、大纲披露、操作行、分页器和跳转链接，并把正文/文章
设为 11pt。链接打印为黑色并带下划线。参考作品本就应当可打印；打印路径是系统的一部分，
不是事后补充。
