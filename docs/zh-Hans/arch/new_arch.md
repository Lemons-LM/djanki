这是项目关于“与 MediaWiki 相比有何新意”的架构文档。

项目全部架构文档请前往[架构文档索引](index.md)。

全部文档请前往[全部文档索引](../index.md)。

警告：如果你编写代码，必须在 [docs 文件夹](..) 中对应的具体文档文件里撰写架构说明，并为函数编写 docstring！！！

## 新架构

1. 事务性核心采用 Django/Python，而非 PHP。其他组件在版本化契约之后保持语言中立
   （ADR 0014）。
2. 一切皆为属性，甚至标题，且属于核心类别。因此易于更新。
3. 我们希望在 Djanki 上能够使用所有 MediaWiki 工具，甚至函数。
4. RESTful API。而非 `api.php?action=xxx`。
5. 每个组件在版本化契约之后都可替换。解析与搜索以 Rust 为先；无状态读取/网关层可以
   使用 Go。未经新的 ADR，核心一致性边界不会被拆分。

## 语言中立组件

[ADR 0014](decisions/0014-replaceable-components-and-language-neutrality.md) 定义了
边界规则。每个组件都必须暴露版本化契约、拥有自己的数据、仅通过网络或消息总线与其他组件
通信、独立部署，并通过一套桩实现也能通过的一致性测试套件。语言是该契约背后的实现细节。

事务性核心仍是一个组件：其语言可以改变，但未经新的 ADR，其一致性边界不会被拆分。解析与
搜索是首批脱离 Python 的生产组件；两者都是 Rust 服务。无状态读取/网关层是构建时使用 Go 的
自然位置。可操作的组件目录、契约与检查清单见
[组件](components.md)。

## 已实现的设计选择

- **一个修订就是一份完整快照。** MediaWiki 有单独的文本/类别概念；Djanki 存储一个带有
  命名槽位（`main`、`properties`）的 `Revision`。标题编辑与文本编辑都会产生一份完整、
  可永久链接的修订。
- **全局 revid 加可读 slug。** `Revision.id` 是与 MediaWiki 兼容的数字 `oldid`；
  `p{page_id}-r{n}` 是简短的外部 slug。
- **标题是带绑定投影的属性。** `properties.titles` 是唯一权威来源。`TitleBinding` 是
  可重建索引，保留已释放的行，因此标题历史和此前的页面归属仍可查询。普通编辑绝不会
  抢占一个活动标题；移动是显式操作。
- **内容寻址存储。** 不可变的 `Content` 行按 `(content_model, sha1)` 去重，因此未变更的
  槽位在多个修订之间共享。
- **权限有真正的归属。** 页面权限归属 `Page`，文件权限归属 `File`，用户权限归属
  `WikiUser`，站点权限归属 `SiteConfig`。对象级检查结合权限、封禁与页面保护。
- **兼容性位于边缘。** 内部模型不由 `api.php?action=...` 塑造；一个轻量的 MediaWiki
  适配器可以转换到相同的服务。
- **运维状态是显式的。** 页面保护是按操作存储、带过期时间的结构化行，并有仅追加日志；
  封禁是仅追加的历史行，活动状态为派生值。两者都不隐藏在 JSON 或布尔标志中。
- **类别跟随标题。** `CategoryBinding` 是 `properties.categories` 的保留释放历史的投影，
  在同一修订事务中维护。

## 内容语言

主槽位默认为 `markdown` 内容模型（ADR 0015）。Markdown 是 CommonMark 加上 wiki 链接、
模板/解析器函数以及 CJK 安全的强调语法。`wikitext` 仍可用于 MediaWiki 兼容页面和
`api.php` 适配器；渲染器根据槽位的 `content_model` 分派。
