"""Tests for template expansion."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import Permission
from django.utils import timezone

from apps.core.models.protection import PageProtection
from apps.core.permissions import can
from apps.core.services.pages import create_page, edit_page
from apps.core.services.protection import protect_page
from apps.template.models import TemplateBinding
from apps.template.services.projections import rebuild_template_bindings
from apps.template.services.transclusion import expand_templates

pytestmark = pytest.mark.django_db


def test_template_expansion_supports_arguments_and_nested_templates(user):
    """Templates expand positionals, defaults and nested invocations."""
    create_page(
        title="Greeting",
        namespace=10,
        main_content="Hello {{{1|world}}}!",
        author=user,
    )
    create_page(
        title="Wrapper",
        namespace=10,
        main_content="Start {{Greeting|{{{name|friend}}}}} End",
        author=user,
    )

    expanded = expand_templates(
        "Before {{Wrapper|name=Ada}} after",
        user=user,
    )

    assert expanded == "Before Start Hello Ada! End after"


def test_template_cycles_are_omitted(user):
    """Circular template references terminate without recursive expansion."""
    create_page(
        title="Cycle A",
        namespace=10,
        main_content="A{{Cycle B}}",
        author=user,
    )
    create_page(
        title="Cycle B",
        namespace=10,
        main_content="B{{Cycle A}}",
        author=user,
    )

    assert expand_templates("{{Cycle A}}", user=user) == "AB"


def test_template_bindings_follow_source_revisions_and_rebuild(user):
    """Current bindings track distinct resolved templates and rebuild cleanly."""
    template = create_page(
        title="Bound template",
        namespace=10,
        main_content="Content",
        author=user,
    ).value
    source = create_page(
        title="Bound source",
        main_content="{{Bound template}} {{Bound template}}",
        author=user,
    ).value

    binding = TemplateBinding.objects.get(source_page=source)
    assert binding.template_page_id == template.pk
    assert binding.source_revision_id == source.current_revision_id
    assert rebuild_template_bindings(check_only=True) == 0

    edit_page(
        page_id=source.pk,
        author=user,
        base_revid=source.current_revision_id,
        main="No template here",
    )
    assert not TemplateBinding.objects.filter(source_page=source).exists()
    assert rebuild_template_bindings(check_only=True) == 0


def test_markdown_pages_use_markdown_template_facts(user):
    """Markdown content models project transclusions through their own facts."""
    template = create_page(
        title="Markdown template",
        namespace=10,
        main_content="Content",
        author=user,
    ).value
    source = create_page(
        title="Markdown template source",
        main_content="{{Markdown template}}",
        author=user,
        content_model="markdown",
    ).value
    assert TemplateBinding.objects.filter(source_page=source, template_page=template).exists()


def test_module_invocations_create_dependency_bindings(user):
    """#invoke records a binding to the Module page and rebuilds cleanly."""
    module = create_page(
        title="Bound Module",
        namespace=828,
        main_content=MODULE_GREETER,
        author=user,
    ).value
    source = create_page(
        title="Module Source",
        main_content="{{#invoke:Bound Module|hello|world}}",
        author=user,
    ).value

    binding = TemplateBinding.objects.get(source_page=source, template_page=module)
    assert binding.source_revision_id == source.current_revision_id
    assert rebuild_template_bindings(check_only=True) == 0


def test_markdown_sources_bind_invoked_modules(user):
    """Markdown content records module dependencies too."""
    module = create_page(
        title="Markdown Module",
        namespace=828,
        main_content=MODULE_GREETER,
        author=user,
    ).value
    source = create_page(
        title="Markdown Module Source",
        main_content="{{#invoke:Markdown Module|hello|world}}",
        author=user,
        content_model="markdown",
    ).value

    assert TemplateBinding.objects.filter(source_page=source, template_page=module).exists()


def test_cascading_protection_traverses_module_bindings(user, plain_user):
    """A cascading source protects the Module pages it invokes."""
    module = create_page(
        title="Protected Module",
        namespace=828,
        main_content=MODULE_GREETER,
        author=user,
    ).value
    protected = create_page(
        title="Invoking Source",
        main_content="{{#invoke:Protected Module|hello|world}}",
        author=user,
    ).value
    permission = Permission.objects.get(content_type__app_label="core", codename="edit_page")
    plain_user.user_permissions.add(permission)
    protect_page(
        page_id=protected.pk,
        author=user,
        base_revid=protected.current_revision_id,
        protection={"edit": "sysop"},
        cascade=True,
    )

    assert not can(plain_user, "edit", module)


def test_cascading_protection_applies_through_nested_templates_and_lifts_on_edit(user, plain_user):
    """Cascade enforcement traverses nested template references and updates on edit."""
    leaf = create_page(
        title="Cascade leaf",
        namespace=10,
        main_content="Leaf",
        author=user,
    ).value
    create_page(
        title="Cascade middle",
        namespace=10,
        main_content="{{Cascade leaf}}",
        author=user,
    )
    protected = create_page(
        title="Protected source",
        main_content="{{Cascade middle}}",
        author=user,
    ).value
    permission = Permission.objects.get(content_type__app_label="core", codename="edit_page")
    plain_user.user_permissions.add(permission)

    protect_page(
        page_id=protected.pk,
        author=user,
        base_revid=protected.current_revision_id,
        protection={"edit": "sysop"},
        cascade=True,
    )
    assert not can(plain_user, "edit", leaf)

    base_revid = protected.current_revision_id
    assert base_revid is not None
    edit_page(
        page_id=protected.pk,
        author=user,
        base_revid=base_revid,
        main="No transclusions",
    )
    assert can(plain_user, "edit", leaf)


def test_expired_cascading_protection_does_not_apply(user, plain_user):
    """An expired cascading protection is ignored by inherited permission checks."""
    template = create_page(
        title="Expiring template",
        namespace=10,
        main_content="Template",
        author=user,
    ).value
    protected = create_page(
        title="Expiring source", main_content="{{Expiring template}}", author=user
    ).value
    permission = Permission.objects.get(content_type__app_label="core", codename="edit_page")
    plain_user.user_permissions.add(permission)
    protect_page(
        page_id=protected.pk,
        author=user,
        base_revid=protected.current_revision_id,
        protection={"edit": "sysop"},
        cascade=True,
        expires_at=timezone.now() + timedelta(minutes=5),
    )
    assert not can(plain_user, "edit", template)

    PageProtection.objects.filter(page=protected, action="edit").update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert can(plain_user, "edit", template)


def test_parser_functions_and_magic_words(user):
    """Common parser functions and magic words expand without page lookups."""
    assert expand_templates("{{#if:yes|A|B}}", user=user) == "A"
    assert expand_templates("{{#if:|A|B}}", user=user) == "B"
    assert expand_templates("{{#ifeq:1|1.0|same|different}}", user=user) == "same"
    assert expand_templates("{{#ifeq:a|b|same|different}}", user=user) == "different"
    assert expand_templates("{{#switch:b|a=A|b=B|#default=D}}", user=user) == "B"
    assert expand_templates("{{#switch:z|a=A|#default=D}}", user=user) == "D"
    assert expand_templates("{{#expr:1+2*3}}", user=user) == "7"
    assert expand_templates("{{#expr:(8-2)/4}}", user=user) == "1.5"
    assert expand_templates("{{#expr:1/0}}", user=user) == ""
    assert expand_templates("{{!}}", user=user) == "|"
    assert (
        expand_templates(
            "{{PAGENAME}}/{{FULLPAGENAME}}/{{NAMESPACE}}/{{BASEPAGENAME}}",
            user=user,
            context_title="User:Alice/Notes",
        )
        == "Alice/Notes/User:Alice/Notes/User/Alice"
    )
    assert expand_templates("{{SITENAME}}", user=user) == "Djanki"


def test_include_directives_shape_transcluded_content(user):
    """noinclude is dropped and includeonly is unwrapped during transclusion."""
    create_page(
        title="Documented",
        namespace=10,
        main_content=(
            "Visible"
            "<noinclude>Documentation {{Missing}}</noinclude>"
            "<includeonly>Only here</includeonly>"
        ),
        author=user,
    )

    assert expand_templates("{{Documented}}", user=user) == "VisibleOnly here"


def test_onlyinclude_restricts_transclusion_to_marked_blocks(user):
    """When onlyinclude blocks exist, only their contents are transcluded."""
    create_page(
        title="Only Parts",
        namespace=10,
        main_content="Before<onlyinclude>Keep</onlyinclude>After<onlyinclude>More</onlyinclude>",
        author=user,
    )

    assert expand_templates("{{Only Parts}}", user=user) == "KeepMore"


def test_comments_are_stripped_before_expansion(user):
    """Comments never contribute text or expand template syntax."""
    create_page(
        title="Commented",
        namespace=10,
        main_content="X<!-- {{Missing}} -->Y",
        author=user,
    )

    assert expand_templates("A<!-- {{Missing}} -->B", user=user) == "AB"
    assert expand_templates("{{Commented}}", user=user) == "XY"


def test_nested_parameter_defaults_resolve(user):
    """A parameter default may reference another parameter."""
    create_page(
        title="Nested Default",
        namespace=10,
        main_content="[{{{1|{{{2|fallback}}}}}}]",
        author=user,
    )

    assert expand_templates("{{Nested Default}}", user=user) == "[fallback]"
    assert expand_templates("{{Nested Default|2=second}}", user=user) == "[second]"
    assert expand_templates("{{Nested Default|first}}", user=user) == "[first]"


def test_extended_parser_functions(user):
    """ifexpr, titleparts, time and defaultsort follow their documented shapes."""
    assert expand_templates("{{#ifexpr:1+1|yes|no}}", user=user) == "yes"
    assert expand_templates("{{#ifexpr:0|yes|no}}", user=user) == "no"
    assert expand_templates("{{#titleparts:A/B/C|2}}", user=user) == "A/B"
    assert expand_templates("{{#titleparts:A/B/C|2|2}}", user=user) == "B/C"
    assert expand_templates("{{#time:Y|2020-05-06}}", user=user) == "2020"
    assert expand_templates("{{#time:m/d/Y|2020-05-06}}", user=user) == "05/06/2020"
    assert expand_templates("{{#time:Y-m-d|2020-05-06|+1 day}}", user=user) == "2020-05-07"
    assert expand_templates("{{#time:Y|not a date}}", user=user) != ""
    assert expand_templates("{{DEFAULTSORT:Key}}Text", user=user) == "Text"
    assert expand_templates("{{DISPLAYTITLE:Name}}Text", user=user) == "Text"


MODULE_GREETER = """
local p = {}
function p.hello(frame)
  return "Hello " .. frame.args[1] .. "!"
end
function p.named(frame)
  return frame.args["name"] .. "/" .. frame.args["missing"]
end
return p
"""


def test_invoke_runs_lua_modules_with_arguments(user):
    """#invoke loads a Module page and passes positional and named arguments."""
    create_page(
        title="Greeter",
        namespace=828,
        main_content=MODULE_GREETER,
        author=user,
    )

    assert expand_templates("{{#invoke:Greeter|hello|world}}", user=user) == "Hello world!"
    assert expand_templates("{{#invoke:Greeter|named|name=Ada}}", user=user) == "Ada/"


def test_invoke_module_can_expand_templates(user):
    """frame:expandTemplate transcludes a template with supplied arguments."""
    create_page(title="Box", namespace=10, main_content="[{{{1|}}}]]", author=user)
    create_page(
        title="Boxer",
        namespace=828,
        main_content=(
            "local p = {}\n"
            "function p.render(frame)\n"
            '  return frame:expandTemplate{title="Box", args={"inside"}}\n'
            "end\n"
            "return p\n"
        ),
        author=user,
    )

    assert expand_templates("{{#invoke:Boxer|render}}", user=user) == "[inside]]"


def test_invoke_result_is_parsed_as_wikitext(user):
    """Text returned by a module is expanded like ordinary wikitext."""
    create_page(title="Box", namespace=10, main_content="[{{{1|}}}]]", author=user)
    create_page(
        title="Wikitext Returner",
        namespace=828,
        main_content=(
            "local p = {}\n"
            "function p.render(frame)\n"
            '  return "Prefix {{Box|via module}} suffix"\n'
            "end\n"
            "return p\n"
        ),
        author=user,
    )

    assert expand_templates("{{#invoke:Wikitext Returner|render}}", user=user) == (
        "Prefix [via module]] suffix"
    )


def test_invoke_frame_exposes_the_parent_template(user):
    """frame:getParent() returns the template frame with its arguments."""
    create_page(
        title="Caller",
        namespace=10,
        main_content="{{#invoke:Parent|echo}}",
        author=user,
    )
    create_page(
        title="Parent",
        namespace=828,
        main_content=(
            "local p = {}\n"
            "function p.echo(frame)\n"
            '  return frame:getParent().args["who"]\n'
            "end\n"
            "return p\n"
        ),
        author=user,
    )

    assert expand_templates("{{Caller|who=Ada}}", user=user) == "Ada"


def test_invoke_module_errors_degrade_to_empty_text(user):
    """Syntax errors, missing functions and runtime errors never break rendering."""
    create_page(title="Broken", namespace=828, main_content="this is not lua", author=user)
    create_page(
        title="Partial",
        namespace=828,
        main_content="local p = {}\nfunction p.fine() return 'ok' end\nreturn p\n",
        author=user,
    )
    create_page(
        title="Exploding",
        namespace=828,
        main_content="local p = {}\nfunction p.boom() error('nope') end\nreturn p\n",
        author=user,
    )

    assert expand_templates("{{#invoke:Broken|run}}", user=user) == ""
    assert expand_templates("{{#invoke:Partial|missing}}", user=user) == ""
    assert expand_templates("{{#invoke:Exploding|boom}}", user=user) == ""
    assert expand_templates("{{#invoke:Partial|fine}}", user=user) == "ok"


def test_invoke_module_cycles_terminate(user):
    """A module that transcludes a template invoking it again is bounded."""
    create_page(
        title="Loop",
        namespace=10,
        main_content="{{#invoke:Loop|run}}",
        author=user,
    )
    create_page(
        title="Loop",
        namespace=828,
        main_content=(
            "local p = {}\n"
            "function p.run(frame)\n"
            '  return frame:expandTemplate{title="Loop"}\n'
            "end\n"
            "return p\n"
        ),
        author=user,
    )

    assert expand_templates("{{#invoke:Loop|run}}", user=user) == ""


def test_invoke_exposes_a_documented_mw_subset(user):
    """mw.text, mw.ustring, mw.title and mw.site cover the common module needs."""
    create_page(title="Target Page", main_content="Target body", author=user)
    create_page(
        title="Surface",
        namespace=828,
        main_content=(
            "local p = {}\n"
            "function p.helpers(frame)\n"
            '  local word = mw.text.trim("  hi  ")\n'
            '  local length = mw.ustring.len("汉字")\n'
            '  return word .. ":" .. length .. ":" .. mw.site.siteName\n'
            "end\n"
            "function p.lookup(frame)\n"
            '  local title = mw.title.new("Target Page")\n'
            '  return title.text .. "/" .. tostring(title.exists) .. "/" .. title:getContent()\n'
            "end\n"
            "return p\n"
        ),
        author=user,
    )

    assert expand_templates("{{#invoke:Surface|helpers}}", user=user) == "hi:2:Djanki"
    assert (
        expand_templates("{{#invoke:Surface|lookup}}", user=user) == "Target Page/true/Target body"
    )


def test_invoke_lua_sandbox_removes_io_and_os(user):
    """Modules cannot reach the filesystem, process or module loader."""
    create_page(
        title="Sandboxed",
        namespace=828,
        main_content=(
            "local p = {}\n"
            "function p.check(frame)\n"
            "  if io == nil and os == nil and package == nil and require == nil then\n"
            '    return "sandboxed"\n'
            "  end\n"
            '  return "unsafe"\n'
            "end\n"
            "return p\n"
        ),
        author=user,
    )

    assert expand_templates("{{#invoke:Sandboxed|check}}", user=user) == "sandboxed"


def test_invoke_without_lupa_degrades_to_empty(user, monkeypatch):
    """When the optional Lua dependency is absent, #invoke renders as empty text."""
    create_page(title="Greeter", namespace=828, main_content=MODULE_GREETER, author=user)
    monkeypatch.setattr("apps.template.services.lua.LuaRuntime", None)

    assert expand_templates("{{#invoke:Greeter|hello|world}}", user=user) == ""


def test_ifexist_uses_page_visibility(user):
    """#ifexist branches on a readable page."""
    create_page(title="Existing target", main_content="Text", author=user)

    assert expand_templates("{{#ifexist:Existing target|yes|no}}", user=user) == "yes"
    assert expand_templates("{{#ifexist:Missing target|yes|no}}", user=user) == "no"
