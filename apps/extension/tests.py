"""Tests for the typed hook registry and the plugin host."""

from __future__ import annotations

import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.extension.plugins import (
    Plugin,
    PluginDependencyError,
    hookimpl,
    load_plugins,
    plugin_summary,
    registered_plugins,
    reset_plugins,
)
from apps.search.services.index import search_documents
from common.hooks import (
    ErrorPolicy,
    HookKind,
    HookRegistry,
    HookRegistrationError,
    HookSpec,
    hook_registry,
)
from tests.factories import make_page

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_plugins():
    """Keep plugin state and test implementations out of other tests."""
    reset_plugins()
    yield
    reset_plugins()


SETUP_ORDER: list[str] = []


class PriorityPlugin(Plugin):
    """Register two interface-text filters in reverse priority order."""

    name = "test.priority"
    version = "1.2.3"
    description = "Filter ordering fixture"

    def setup(self, api) -> None:
        """Register a late and an early filter."""
        api.register(
            "interface.text",
            lambda value, **_: f"{value}!",
            name="bang",
            priority=10,
        )
        api.register(
            "interface.text",
            lambda value, **_: f"{value}?",
            name="question",
            priority=5,
        )


class DecoratedPlugin(Plugin):
    """Use the declarative ``@hookimpl`` decoration."""

    name = "test.decorated"

    @hookimpl("interface.text", priority=1)
    def bracket(self, value, **_):
        """Wrap text in brackets."""
        return f"[{value}]"

    def setup(self, api) -> None:
        """Register decorated methods."""
        api.implementing(self)


class DependencyPlugin(Plugin):
    """Require another plugin and record setup order."""

    name = "test.dependent"
    requires = ("test.base",)

    def setup(self, api) -> None:
        """Record that the dependent sets up after its requirement."""
        SETUP_ORDER.append("dependent")


class BasePlugin(Plugin):
    """A plugin with no requirements."""

    name = "test.base"

    def setup(self, api) -> None:
        """Record that the base sets up first."""
        SETUP_ORDER.append("base")


class BrokenPlugin(Plugin):
    """Fail on purpose during setup."""

    name = "test.broken"

    def setup(self, api) -> None:
        """Raise a deterministic error."""
        raise RuntimeError("broken plugin")


def test_plugins_run_in_priority_order_and_support_decorators():
    """Lower priorities run first; ``@hookimpl`` registers bound methods."""
    load_plugins(targets=["apps.extension.tests.PriorityPlugin"])
    load_plugins(targets=["apps.extension.tests.DecoratedPlugin"])
    try:
        # priority 1 (decorated) -> 5 (question) -> 10 (bang)
        assert hook_registry.apply_filters("interface.text", "x") == "[x]?!"
    finally:
        reset_plugins()


def test_dependency_order_is_topological():
    """A plugin sets up only after the plugins it requires."""
    SETUP_ORDER.clear()
    load_plugins(
        targets=[
            "apps.extension.tests.DependencyPlugin",
            "apps.extension.tests.BasePlugin",
        ]
    )
    try:
        assert SETUP_ORDER == ["base", "dependent"]
    finally:
        SETUP_ORDER.clear()
        reset_plugins()


def test_missing_dependency_is_a_hard_error():
    """A required plugin that is not configured fails startup."""
    with pytest.raises(PluginDependencyError):
        load_plugins(targets=["apps.extension.tests.DependencyPlugin"])


def test_setup_failure_is_strict_by_default(settings):
    """A failing plugin raises and its registrations are rolled back."""
    settings.DJANKI_PLUGIN_STRICT = True
    with pytest.raises(Exception, match="broken plugin"):
        load_plugins(targets=["apps.extension.tests.BrokenPlugin"])
    assert "test.broken" in {entry.name for entry in registered_plugins()}


def test_signature_validation_rejects_missing_parameters():
    """A handler must accept the hook's documented keywords."""
    registry = HookRegistry()
    registry.add_spec(
        HookSpec(name="test.action", kind=HookKind.ACTION, description="", parameters=("a", "b"))
    )

    with pytest.raises(HookRegistrationError, match="does not accept"):

        def handler(a):
            """Accept only one of the two required parameters."""

        registry.register("test.action", "handler", handler)


def test_isolated_error_policy_continues_and_logs(caplog):
    """An isolated hook failure does not abort later implementations."""
    registry = HookRegistry()
    registry.add_spec(
        HookSpec(
            name="test.isolated",
            kind=HookKind.ACTION,
            description="",
            error_policy=ErrorPolicy.ISOLATE,
        )
    )
    calls: list[str] = []

    def fail(**_):
        """Raise after the first call."""
        raise RuntimeError("boom")

    registry.register("test.isolated", "fail", fail)
    registry.register("test.isolated", "ok", lambda **_: calls.append("ok"))

    registry.emit("test.isolated")
    assert calls == ["ok"]
    assert "isolated" in caplog.text


def test_filters_can_decline_to_change_a_value():
    """Returning ``None`` from a filter leaves the incoming value untouched."""
    registry = HookRegistry()
    registry.add_spec(
        HookSpec(name="test.filter", kind=HookKind.FILTER, description="", parameters=("value",))
    )
    registry.register("test.filter", "noop", lambda value, **_: None)

    assert registry.apply_filters("test.filter", "unchanged") == "unchanged"


def test_plugins_management_command_reports_manifest():
    """``manage.py plugins --json`` exposes the manifest and hook counts."""
    load_plugins(targets=["apps.extension.tests.PriorityPlugin"])
    try:
        output = StringIO()
        call_command("plugins", "--json", stdout=output)
        payload = json.loads(output.getvalue())
        entry = next(item for item in payload["plugins"] if item["name"] == "test.priority")
        assert entry["version"] == "1.2.3"
        assert len(entry["implementations"]) == 2
    finally:
        reset_plugins()


def test_plugin_summary_is_stable_and_json_friendly():
    """Diagnostics expose plain data, not callables or model objects."""
    load_plugins(targets=["apps.extension.tests.PriorityPlugin"])
    try:
        summary = plugin_summary()
        assert summary[0]["name"] == "test.priority"
        assert summary[0]["source"] == "explicit"
        assert all(isinstance(item, dict) for item in summary[0]["implementations"])
    finally:
        reset_plugins()


def test_entry_point_discovery_uses_the_djanki_group(monkeypatch, settings):
    """An installed package publishing ``djanki.plugins`` is loaded."""
    from apps.extension import plugins as plugins_module

    class FakeEntryPoint:
        """Minimal stand-in for importlib.metadata.EntryPoint."""

        name = "test.priority"

        def load(self):
            """Return the fixture plugin class."""
            return PriorityPlugin

    class FakeEntryPoints:
        """Minimal stand-in for the EntryPoints collection."""

        def select(self, *, group):
            """Return the fixture entry point only for the expected group."""
            return [FakeEntryPoint()] if group == "djanki.plugins" else []

    monkeypatch.setattr(plugins_module, "entry_points", lambda: FakeEntryPoints())
    settings.DJANKI_PLUGIN_ENTRY_POINTS = True

    load_plugins()
    try:
        assert {entry.name for entry in registered_plugins()} == {"test.priority"}
    finally:
        reset_plugins()


def test_search_query_filter_can_rewrite_a_query(user):
    """The search filter sees every query before the backend run it."""

    def rewrite(value, **_):
        """Map the demo alias onto the indexed word."""
        return "haystack" if value == "needle" else value

    make_page(title="Haystack", main="haystack content", author=user)
    hook_registry.register("search.query", "test.alias", rewrite, plugin="test")
    try:
        assert search_documents(query="needle", user=user).count() == 1
    finally:
        hook_registry.unregister("search.query", "test.alias")


def test_render_filter_can_post_process_page_html(client, user):
    """Rendered HTML is a filter value, not a closed pipeline."""
    make_page(title="Filtered", main="Body text", author=user)

    def append(value, **_):
        """Append a marker to the rendered body."""
        return f"{value}<p>filtered</p>"

    hook_registry.register("render.html", "test.append", append, plugin="test")
    try:
        response = client.get(reverse("wiki-page", kwargs={"title": "Filtered"}))
        assert response.status_code == 200
        assert b"<p>filtered</p>" in response.content
    finally:
        hook_registry.unregister("render.html", "test.append")
