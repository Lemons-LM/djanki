# 模板（含模块）与分类系统实施计划

**Goal:** 补齐模板 include 指令、嵌套参数、常用解析器函数与 Lua 模块，并为分类加入
排序键与隐藏分类。

**Spec:** `docs/superpowers/specs/2026-12-09-templates-and-categories-design.md`

## Global Constraints

- Python >= 3.12，SQLite/PostgreSQL 双引擎。
- `lupa` 放入可选 extra `lua`，同时加入 dev 依赖；未安装时 `#invoke` 输出空串。
- ruff/black 行宽 100；`uv run mypy apps config` 通过；每个函数有 docstring。
- 新 UI 文本走 `{% ui %}` / `gettext_lazy`，补齐 zh_Hans。
- 每个任务完成后提交，提交信息以 `Co-Authored-By: Claude Code <noreply@anthropic.com>` 结尾。

---

### Task 1: 分类排序键数据模型与投影

**Files:**
- Modify: `apps/property/models/category.py`
- Create: `apps/property/migrations/0002_categorybinding_sort_key.py`（生成）
- Modify: `apps/core/services/content.py`
- Modify: `apps/property/services/categories.py`
- Modify: `apps/property/selectors.py`
- Modify: `apps/property/tests/test_categories.py`

- [ ] 1.1 `CategoryBinding.sort_key`（`CharField(255, blank=True, default="")`）。
- [ ] 1.2 校验 `properties.categories` 接受字符串或 `{"title", "sort_key"}` 对象，
      以及可选 `properties.default_sort_key`。
- [ ] 1.3 `sync_category_bindings` 解析两种条目，`(display, sort_key)` 变化时释放重建。
- [ ] 1.4 `rebuild_category_bindings` 与重建比较逻辑纳入排序键。
- [ ] 1.5 `category_members` 按有效排序键（显式 → 默认 → 成员页标题）排序。
- [ ] 1.6 测试：对象/字符串混用、排序、重建、非法值、重建 --check。

### Task 2: 分类排序键的编辑器、API 与 MediaWiki 输出

**Files:**
- Modify: `apps/webui/forms.py`
- Modify: `apps/webui/views/pages.py`
- Modify: `apps/webui/templates/webui/properties.html`
- Modify: `apps/api/views/categories.py`
- Modify: `apps/api/mediawiki/views.py`
- Modify: `apps/api/tests/test_categories.py`（或对应测试文件）
- Modify: `apps/webui/tests.py`

- [ ] 2.1 属性编辑器分类行增加排序键输入与默认排序键字段。
- [ ] 2.2 POST 解析成字符串/对象，保留未修改的 JSON 形状。
- [ ] 2.3 REST 成员序列化 `sort_key`；MediaWiki `prop=categories` 增加有效 `sortkey`。
- [ ] 2.4 测试编辑器、API、MediaWiki 输出。

### Task 3: 隐藏分类

**Files:**
- Modify: `apps/property/selectors.py`
- Modify: `apps/webui/views/pages.py`
- Modify: `apps/webui/views/navigation.py`
- Modify: `apps/webui/templates/webui/category.html`
- Modify: `apps/property/tests/test_categories.py`
- Modify: `apps/webui/tests.py`

- [ ] 3.1 `hidden_category_keys(keys)` 批量检测 `__HIDDENCAT__`。
- [ ] 3.2 页面底部分类栏过滤隐藏分类；分类页显示提示。
- [ ] 3.3 测试：隐藏分类不出现在页面栏、分类页提示、普通分类不受影响。

### Task 4: 模板 include 指令、嵌套参数与新解析器函数

**Files:**
- Modify: `apps/template/services/transclusion.py`
- Modify: `apps/template/tests.py`

- [ ] 4.1 注释剥离与 `<noinclude>` / `<includeonly>` / `<onlyinclude>`。
- [ ] 4.2 嵌套参数默认值递归替换。
- [ ] 4.3 `#ifexpr`、`#iferror`、`#titleparts`、`#time`、`DEFAULTSORT`/`DISPLAYTITLE`。
- [ ] 4.4 测试覆盖各指令、嵌套默认值与函数。

### Task 5: Module 命名空间与 `#invoke` Lua 沙箱

**Files:**
- Modify: `apps/core/namespaces.py`
- Modify: `pyproject.toml`（lupa extra）
- Create: `apps/template/services/lua.py`
- Modify: `apps/template/services/transclusion.py`
- Modify: `apps/template/tests.py`

- [ ] 5.1 `MODULE = 828` / `MODULE_TALK = 829`，首字母大小写规则。
- [ ] 5.2 `LuaModuleRuntime`：沙箱、内存上限、模块缓存、`frame`/`mw` 子集。
- [ ] 5.3 `#invoke` 解析、权限、循环、预算、错误降级。
- [ ] 5.4 测试：模块返回值、参数、frame 父帧、expandTemplate、错误/循环、权限。

### Task 6: 模块依赖绑定与重建

**Files:**
- Modify: `apps/template/services/projections.py`
- Modify: `apps/template/tests.py`

- [ ] 6.1 扫描 `#invoke` 目标并写入 `TemplateBinding`。
- [ ] 6.2 `rebuild_template_bindings` / `--check` 纳入模块页。
- [ ] 6.3 级联保护通过模块页生效的测试。

### Task 7: 文档、ADR、i18n 与全量验证

**Files:**
- Create: `docs/arch/decisions/0025-template-modules-and-category-sort-keys.md`
- Modify: `docs/arch/decisions/index.md`
- Modify: `docs/apps/template/index.md`
- Modify: `docs/apps/property/index.md`
- Modify: `docs/apps/webui/index.md`
- Modify: `docs/apps/api/index.md`
- Modify: `docs/arch/mw-feature-survey.md`
- Modify: `docs/todo.md`
- Modify: `CLAUDE.md`
- Modify: `locale/zh_Hans/LC_MESSAGES/django.po`
- Modify: `apps/interface/contracts/messages.json`（生成）

- [ ] 7.1 ADR 与应用文档。
- [ ] 7.2 zh_Hans 翻译与消息注册表。
- [ ] 7.3 全量测试、ruff、black、mypy、Django check、重建检查。
