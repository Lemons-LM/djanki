# Template App

`apps.template.services.transclusion.expand_templates()` provides bounded template
transclusion for the browser page renderer. Template names resolve in namespace 10;
positional/named arguments and `{{{name|default}}}` parameters are supported, and
defaults may reference other parameters (`{{{1|{{{2|fallback}}}}}}`).

Expansion is depth-limited, avoids cycles, and omits unresolved or unreadable
templates. HTML comments are stripped before expansion. Transcluded template text
honours `<noinclude>`, `<includeonly>` and `<onlyinclude>`; if any onlyinclude blocks
exist only their contents are transcluded. The source revision is never modified.

## Lua modules

`Module:` (828) and `Module talk:` (829) are built-in namespaces. A module page stores
Lua source in its main slot and is invoked with:

```wikitext
{{#invoke:Module name|function|positional|name=value}}
```

`apps.template.services.lua.LuaModuleRuntime` embeds Lua through the optional `lupa`
dependency (`uv sync --extra lua`). One runtime is reused for all modules expanded on a
page. Modules see this documented subset of Scribunto:

- `frame.args` (positional keys are reachable as `frame.args[1]` and `frame.args["1"]`;
  missing keys return `""`)
- `frame:getParent()` and `frame:getTitle()`
- `frame:expandTemplate{title=..., args={...}}`
- `frame:callParserFunction{name=..., args={...}}` and
  `frame:callParserFunction(name, {args...})`
- `mw.text` (`trim`, `lower`, `upper`, `len`, `sub`, `ucfirst`, `lcfirst`, `split`)
- `mw.ustring` (`len`, `sub`, `lower`, `upper`; Unicode-aware)
- `mw.title.new` with `text`, `prefixedText`, `fullText`, `namespace`, `nsText`,
  `exists`, `id`, `isRedirect` and `getContent()`
- `mw.site.siteName`, `mw.log` and `mw.logObject`

Module output is parsed as wikitext, so a module may return template calls.

The sandbox removes `io`, `os`, `package`, `debug`, `require`, `dofile`, `loadfile`,
`load`, `loadstring`, `collectgarbage`, `coroutine` and `arg`, caps memory at 64 MiB and aborts a
module after five million instructions. Any Lua or Python failure is logged and
renders empty text. Without `lupa`, `#invoke` also renders empty text and
`manage.py check` reports `template.W001`; install the extra to enable modules.

Modules are trusted code: the sandbox bounds bugs rather than hostile editors, so
grant Module-namespace editing only to trusted users.

See [ADR 0025](../../arch/decisions/0025-template-modules-and-category-sort-keys.md).

## Template bindings

`TemplateBinding` is a rebuildable projection of each source page's transcluded
template **and module** pages. New revisions synchronize the bindings in the revision
transaction, using parse-v1 facts for wikitext and markdown-parser facts for Markdown,
plus a scan of `{{#invoke:...}}` targets; deleting a source page removes its bindings
and restoring resynchronizes them. The registered resolver uses the bindings to apply
active cascading protections through nested transclusions, up to ten source-page hops.
Deleted/suppressed sources and expired protections do not contribute. Rebuild or
inspect the projection with:

```bash
uv run python manage.py rebuild_template_bindings
uv run python manage.py rebuild_template_bindings --check
```

Core owns the projection and cascade-resolver registries. The template app registers
both from `AppConfig.ready()` to avoid a core-to-template import dependency.

```bash
uv run pytest apps/template/tests.py apps/parser/tests.py -q
```

## Parser functions and magic words

`expand_templates` evaluates common parser functions before falling back to page
transclusion:

- `#if`, `#ifeq`, `#switch`, `#expr` (numeric arithmetic), `#ifexist`
- `#ifexpr`, `#iferror`, `#titleparts`, `#time` (common single-letter format codes)
- `DEFAULTSORT` and `DISPLAYTITLE` expand to empty text; category sort keys come from
  the properties slot
- magic words `PAGENAME`, `FULLPAGENAME`, `NAMESPACE`, `BASEPAGENAME`,
  `SUBPAGENAME`, `SITENAME`, `NUMBEROFPAGES`, `NUMBEROFFILES`, `CURRENTYEAR`,
  `CURRENTMONTH`, `CURRENTMONTHNAME`, `CURRENTDAY`, `CURRENTTIME`, and `{{!}}` for a
  literal pipe.

Page-dependent magic words use the optional `context_title` argument; the web UI and
MediaWiki `action=parse` pass the page title. Unsupported functions expand to an
empty string.
