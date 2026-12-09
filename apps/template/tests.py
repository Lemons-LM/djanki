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


def test_ifexist_uses_page_visibility(user):
    """#ifexist branches on a readable page."""
    create_page(title="Existing target", main_content="Text", author=user)

    assert expand_templates("{{#ifexist:Existing target|yes|no}}", user=user) == "yes"
    assert expand_templates("{{#ifexist:Missing target|yes|no}}", user=user) == "no"
