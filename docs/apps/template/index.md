# Template App

`apps.template.services.transclusion.expand_templates()` provides bounded template
transclusion for the browser page renderer. Template names resolve in namespace 10;
positional/named arguments and `{{{name|default}}}` parameters are supported.

Expansion is depth-limited, avoids cycles, and omits unresolved or unreadable
templates. This is intentionally a small subset: parser functions, full nested
parameter parsing and MediaWiki's complete template semantics (notably Scribunto/Lua) are not implemented; the common parser-function and magic-word subset is supported.

`TemplateBinding` is a rebuildable projection of each source page's transcluded
template pages. New revisions synchronize the bindings in the revision transaction,
using parse-v1 facts for wikitext and markdown-parser facts for Markdown; deleting a
source page removes its bindings and restoring resynchronizes them. The registered
resolver uses the bindings to apply active cascading protections through nested
transclusions, up to ten source-page hops. Deleted/suppressed sources and expired
protections do not contribute. Rebuild or inspect the projection with:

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
- magic words `PAGENAME`, `FULLPAGENAME`, `NAMESPACE`, `BASEPAGENAME`,
  `SUBPAGENAME`, `SITENAME`, `NUMBEROFPAGES`, `NUMBEROFFILES`, and `{{!}}` for a
  literal pipe.

Page-dependent magic words use the optional `context_title` argument; the web UI and
MediaWiki `action=parse` pass the page title. Unsupported functions expand to an
empty string.
