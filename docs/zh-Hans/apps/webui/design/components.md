# 组件

> 2026-12-07 重设计后的组件清单以英文版 [components.md](../../../../apps/webui/design/components.md)
> 为准；本页保留早期阅读界面的说明。外壳类名现为 `.app-header`、`.app-body`、
> `.site-nav`、`.page-tabs`、`.card`、`.editor-*` 和 `.toolbar`。


界面的词汇表：每个类用于什么、期望什么标记、必须支持哪些状态。Token 见
[tokens.md](tokens.md)；可访问性规则见 [accessibility.md](accessibility.md)；每个
组件的理由见 [index.md](index.md)。

命名是 `block__element--modifier`。不是组件变体的状态，用 `is-*` 类
（`.is-positive`、`.is-watched`）或 ARIA 属性（`aria-current`、`aria-invalid`、
`disabled`）。如果修饰符能说明差异，就不要发明新组件。

## 布局外壳

### `.skip-link`

第一个可聚焦元素；获得焦点时滑入视图，目标为 `#content`。

```html
<a class="skip-link" href="#content">跳转到内容</a>
```

### `.shell`, `.shell--split`, `.main`

`.shell` 把框架限制在 `--frame` 并应用流式行内边距。`.shell--split` 在 ≥80rem 时
增加导航列。`.main` 负责页面的垂直节奏。

```html
<div class="shell shell--split">
  <aside class="site-sidebar">…</aside>
  <main class="main" id="content">…</main>
</div>
```

### `.page-column`, `.page-column--narrow`

把页面限制在 68ch 行宽；`--narrow` 用于登录、注册等单列表单（26rem）。

### `.doc`, `.doc--outlined`, `.doc-margin`

阅读网格。`--outlined` 在 ≥72rem 时增加右侧页边列；`.doc-margin` 承载大纲。没有
大纲时，网格是单一居中列。

```html
<div class="doc doc--outlined doc--has-outline">
  <header class="doc-head">…</header>
  <div class="doc-body">…</div>
  <footer class="doc-foot">…</footer>
  <aside class="doc-margin"><nav class="outline">…</nav></aside>
</div>
```

## 导航与外壳

### `.site-header`, `.site-header__inner`

吸顶页头，高度 `--header-h`，底部一条细线。包含品牌、搜索表单、账户槽和菜单披露。
≤40rem 时内侧行换行，搜索占满宽度。

### `.brand`

文字标志和回家的路。Literata 600、墨色、无已访问色。悬停时加下划线。

```html
<a class="brand" href="/">Djanki</a>
```

### `.search`, `.search__input`

页头搜索。一个 `role="search"` 表单，带视觉隐藏标签和视觉隐藏提交按钮；输入框带
placeholder 和当前查询。输入框高 36px，共享控件 token。

```html
<form class="search" method="get" action="/search/" role="search">
  <label class="visually-hidden" for="site-search">搜索页面</label>
  <input class="search__input" id="site-search" type="search" name="q">
  <button class="visually-hidden" type="submit">搜索</button>
</form>
```

### `.account`, `.account__name`, `.account__link`, `.account__form`, `.account__button`

登录后的名称、偏好和退出；或登录。文字链接，存在感最低。`.account__button` 是 POST
表单内的 `.button--link`。

### `.menu`, `.menu__summary`, `.menu__panel`

侧边栏断点以下的导航披露。原生 `<details>`，`≡` 摘要和面板；面板是除 info 面板外
唯一的阴影表面。≥80rem 时隐藏。

### `.nav-tree`, `.nav-tree__heading`, `.nav-tree__list`, `.nav-tree__link`

站点长期存在的目的地。同一个 partial 渲染两次：≥80rem 时进 `.site-sidebar`，以下
进 `.menu__panel`。链接是文字，不是图标。当前目的地是 `aria-current="page"`（墨色、
600），绝不只靠颜色。

```html
<nav class="nav-tree" aria-label="站点">
  <p class="nav-tree__heading">导航</p>
  <ul class="nav-tree__list">
    <li><a class="nav-tree__link" href="/recent-changes/">最近更改</a></li>
    <li><a class="nav-tree__link" aria-current="page" href="/watchlist/">监视列表</a></li>
  </ul>
</nav>
```

### `.site-sidebar`

≥80rem 时的吸顶桌面导航列（12.5rem）。低于此宽度隐藏；菜单接管。

## 阅读表面

### `.running-head`, `.running-head__pair`

标题上方的页面版权页：标签对（最后编辑、编辑者、版本数），用细线分隔，等宽数字。
一个 `<dl>`，每对一个 `div`。

```html
<dl class="running-head">
  <div class="running-head__pair"><dt>最后编辑</dt><dd>2026年12月6日</dd></div>
  <div class="running-head__pair"><dt>版本数</dt><dd>128</dd></div>
</dl>
```

### `.doc-head`, `.doc-title`, `.doc-subtitle`, `.doc-actions`, `.doc-actions__form`

标题区块。`.doc-title` 是页面上最大的字，只出现一次。`.doc-subtitle` 只在标题无法
承载状态或范围时存在（页面状态、版本范围、隐私后果）；它不是重复标题的地方。
`.doc-actions` 是标题正下方的操作行；`.doc-actions__form` 是 `display: contents`
包装，让 POST 表单的按钮与链接对齐。

### `.outline`, `.outline__heading`, `.outline__list`, `.outline__link`, `.outline__item--h3`

≥72rem 时右页边的章节索引，由真实的 `h2`/`h3` 标题生成。当前章节是
`aria-current="true"`（墨色、字重、左线）。`h3` 项缩进且更小。吸顶，顶部偏移在
页头下方。

### `.outline-disclosure`

低于 72rem 时，同一个大纲变成文章上方的原生 `<details>`。≥72rem 时隐藏。打开不需要
脚本。

### `.prose`

文章正文：Literata、`--text-body`、`--lh-prose`、68ch、`text-wrap: pretty`。后代
规则覆盖标题、列表、引用、图、表格、代码和链接。图片是直角内容，不是控件。表格使用
等宽数字和细线行。不要在段落周围加卡片或徽章。

### `.doc-foot`, `.doc-foot__label`, `.doc-foot__links`

正文之后的版权页：这是哪个版本、永久链接、页面信息。顶部细线与文章分隔。

## 列表、表格与树

### `.list`, `.list__item`, `.list__item--stacked`, `.list__title`, `.list__meta`, `.list__note`

细线分隔的同类行（页面、分类、搜索命中）。行不是卡片。`--stacked` 去掉尾随的元数据
列，变成单列。`.list__note` 跨行承载限定说明。

```html
<ul class="list">
  <li class="list__item">
    <a class="list__title" href="/wiki/Kassel">Kassel</a>
    <span class="list__meta">128 个版本</span>
  </li>
</ul>
```

### `.table-wrap`, `.table`

表格事实（历史、最近更改、特殊页面列表）。`.table-wrap` 负责水平溢出；`.table` 使用
等宽数字。使用 `th scope="col"`/`row`。`.is-numeric` 让单元格右对齐；`.is-nowrap`
防止日期或计数换行。行悬停使用 `--row-hover`。

### `.tree`

用于分类树的嵌套 `<ul>`，每层左侧一条线。递归；保持标记为真实列表，让屏幕阅读器
获得层级。

### `.listing`, `.listing__item`, `.listing__description`, `.special-header`

特殊页面索引和报告列表：术语、链接和一行范围说明。`.special-header` 让标题和操作在
同一基线上对齐。

### `.special-breadcrumb`

除索引本身外，每个特殊页面返回特殊页面索引的链接。它是导航，不是眉标；在会重复标题
的页面上省略。

### `.rc-filters`, `.rc-filters__primary`, `.rc-filters__footer`, `.rc-filters__more`, `.filter-group`, `.rc-filters__actions`

最近更改的筛选栏。天数、行数、命名空间和用户放在自适应网格中；高级隐藏筛选放在原生
披露里；应用和清除在末尾。摘要是带旋转三角的安静有边框控件，生效筛选数显示为 chip。
表单遵循“一个实心操作”规则：应用是安静的，因为页面的工作是阅读，不是筛选。

### `.rc-table`, `.rc-time`, `.rc-links`, `.rc-page`, `.rc-badges`, `.rc-summary`

最近更改表格：时间（版本链接加差异/历史）、页面标题和状态 chip、带符号字节数、
编辑者和摘要。时间戳使用 `Y-m-d H:i`，列扫描不依赖月份名称翻译；chip 使用词语
（`new`、`minor`、`bot`、`unpatrolled`），绝不用 `m`/`b`/`!`。

### `.columns`

用于短小、可扫读分组的双列网格（特殊页面索引及类似内容）。≤40rem 时折叠为单列。

## 反馈

### `.chip`, `.chip--attention`, `.chip--danger`, `.chip--success`

行内、带词的状态标记（minor、bot、suppressed、locked、conflict）。绝不只靠颜色：
词就是信号。4px 圆角、12px 字号、无图标。

### `.notice`, `.notice--attention`, `.notice--danger`, `.notice--success`, `.notice__title`

在事情发生前说明后果：旧版本、编辑冲突、注册关闭、邮箱禁用。语义色 3px 前导线、表面
背景，需要时带标题。信息用 `role="status"`；读者必须处理的错误用 `role="alert"`。
通知保留实心前导线；着色边框 token 只用于 chip 和按钮。

### `.empty`, `.empty__title`, `.empty__actions`

把空作为信息：标题说明情况，并给出下一步。不是道歉，也不是描述空白的段落。操作放在
`.empty__actions`。

### `.pager`, `.pager__position`, `.pager__links`

列表下方：位置和两个带标签的方向。版本说 "newer/older"；搜索和列表说
"previous/next"。没有无限滚动。

## 表单与操作

### `.form`, `.field`, `.field__label-row`, `.field__label`, `.field__hint`, `.field__error`, `.errorlist`

单列，标签在字段上方，提示在下方，操作在细线分隔的栏中。`.field__label-row` 把标签
和 info 披露放在同一基线。`.errorlist` 是 Django 的错误列表；以 `--danger` 渲染，
周围字段通过 `.field:has(.errorlist)` 获得危险边框。不要把错误藏在 tooltip 后面，
也不要用 placeholder 代替标签。

### `.input`, `.select`, `.textarea`, `.textarea--source`, `.input--error`

写入路径。输入框高 40px，使用 `--surface`，获得焦点时边框变链接色，错误时变危险色。
`.textarea--source` 是标记编辑器：等宽、`--editor-min-h`、可调整大小、tab-size 2。
`.input--error` 是显式错误变体；`[aria-invalid="true"]` 效果相同。

### `.form-actions`, `.form-actions__spacer`

表单末尾的操作栏：顶部细线、按钮、可选 spacer 把次要操作推到右侧。

### `.checkbox`

复选框和标签在同一基线，13px 界面文字，柔和墨色。原生控件保留键盘行为和全局焦点环。

### `.choice-grid`, `.choice`, `.choice__title`, `.choice__description`

可勾选的选项集合，`Special:UserRights` 用它展示用户组。带边框标签的自适应网格；
每个标签包含复选框、标题和一行描述。选中的选项获得链接色边框；状态由复选框本身
承载，所以颜色绝不是唯一通道。

### `.filter`, `.filter__input`

GET 过滤栏：一个可增长控件和应用它的操作。`.filter .field` 是增长的 flex 项；
`.filter__input` 携带完整的输入框 token，所以单独的过滤输入框仍是一个控件。新过滤器
使用这个；现有的最近更改/监视列表/特殊页面表单保留旧布局。

```html
<form class="filter" method="get">
  <div class="field">
    <label for="namespace-filter">命名空间</label>
    <select class="input filter__input" id="namespace-filter" name="namespace">…</select>
  </div>
  <button class="button" type="submit">过滤</button>
</form>
```

### `.inline-form`

用于行级操作（锁定、释放、监视）的小型行内表单。使用 `inline-flex`，因此能放在段落
元数据里而不变成块。

### `.button`, `.button--primary`, `.button--quiet`, `.button--danger`, `.button--link`, `[aria-current="page"]`

| 类 | 用途 |
| --- | --- |
| `.button` | 安静的默认按钮：悬停前透明，墨色文字，36px。 |
| `.button--primary` | 表单唯一的实心操作。墨色背景、纸色文字、40px。 |
| `.button--quiet` | 有边框但不填充的次要提交。 |
| `.button--danger` | 危险操作：危险墨色、着色边框、悬停危险底。 |
| `.button--link` | 句内或账户槽中的文字操作；带下划线，36px。 |
| `.button[aria-current="page"]` | 当前标签/视图：表面背景、线条边框、墨色、600。不是实心。 |

每个表单一个实心操作。有多个独立表单的页面可以每个表单一个，但只有页面自己的主操作
读起来是下一步；重复的逐行保存如果是同一个动作，可以保留实心。

禁用按钮使用 `:disabled` 或 `aria-disabled="true"`（0.55 不透明度、`not-allowed`）；
按下状态使用 `--surface-sunken`。

## 审阅与偏好

### `.paragraph`, `.paragraph__summary`, `.paragraph__index`, `.paragraph__preview`, `.paragraph__body`, `.paragraph__text`, `.paragraph__meta`, `.paragraph__forms`

`/paragraphs/{title}` 上每段一个 `<details>`。摘要带索引和一行预览；展开后是文本、
元数据、锁定控件和编辑表单。第一行是摘要，不是生成的标题。`.paragraph__meta` 以
12px 界面文字承载锁定状态和时间戳。

### `.tabs`, `.preference-panel`

用于偏好区块或视图的水平链接行。当前标签使用 `aria-current="page"` 和安静的选中
样式，而不是 `button--primary`；下方表单拥有唯一的实心保存按钮。`.preference-panel`
是一个设置区块。

## 特殊内容

### `.facts`

术语/定义的两列 `<dl>`，≤32rem 时折叠为一列。等宽数字，长值使用
`overflow-wrap: anywhere`，术语柔和。

### `.diff`, `.diff__line`, `.diff__text`, `.diff__line--add`, `.diff__line--del`, `.diff__line--hunk`, `.diff__line--meta`

等宽的统一 diff。新增使用成功底，删除使用危险底，hunk 使用下沉表面。符号保留在文本
中，所以复制出的 diff 仍是 diff。行使用 `overflow-wrap: anywhere` 换行。

### `.section`, `.section__title`, `.section__lede`

应用页面和特殊页面中的带标题区块。`.section__title` 是 Literata 600，下方一条细线。
`.section__lede` 只在定义范围或后果时保留；它不是默认副标题。

### `.info`, `.info__trigger`, `.info__glyph`, `.info__panel`, `.info--standalone`

用于可选细节的原生 `<details>` 披露。触发器是带 `i` 字形的 24px 圆（`--standalone`
时为 36px）；面板是下方的小型阴影表面。视觉隐藏的 "More information" 是可访问名称。
它用于可选的格式细节，绝不用于标签、错误或危险警告。Partial：
`apps/webui/templates/webui/_info.html`，上下文变量 `info_text`。

## 工具类

这些位于 `@layer utilities`，不承载组件含义。

| 类 | 效果 |
| --- | --- |
| `.visually-hidden` | 从布局中移除，但仍对辅助技术可用。 |
| `.muted` | `--ink-2`。 |
| `.faint` | `--ink-3`。 |
| `.measure` | 宽度限制在 `--measure`。 |
| `.stack` | 使用 `--s4` 间隙的网格。 |
| `.nowrap` | `white-space: nowrap`。 |
| `.is-positive` / `.is-negative` | 字节增量的成功/危险墨色。 |
| `.is-watched` | 被监视页面的 600 字重。 |

## 微文案

- 标签足够时就只用标签。不要添加重复标签的提示。
- 可选细节放在 `.info` 后面；常驻帮助段落会累积。
- 绝不隐藏表单标签、可访问名称、错误信息，或危险/不可逆操作的警告。
- 删除一句话后，应用首次使用者测试：下一次点击及其后果仍必须清楚。
