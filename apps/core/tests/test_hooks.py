"""Tests for named synchronous extension hooks."""

import pytest

from apps.core.hooks import dispatch_hook, register_hook, registered_hooks, unregister_hook


def test_hooks_run_in_registration_order_and_replace_by_name():
    """Named registrations are idempotent and preserve registration order."""
    calls = []
    register_hook("page.created", "first", lambda **context: calls.append("first"))
    register_hook("page.created", "second", lambda **context: calls.append("second"))
    register_hook("page.created", "first", lambda **context: calls.append("replacement"))

    try:
        dispatch_hook("page.created", event="page.created")
        assert calls == ["replacement", "second"]
        # The user app registers its own hooks at startup; this test only owns the
        # two names it added, and they keep their insertion order at the end.
        assert registered_hooks()["page.created"][-2:] == ("first", "second")
    finally:
        unregister_hook("page.created", "first")
        unregister_hook("page.created", "second")


def test_hook_registry_rejects_undocumented_names():
    """Unknown hook points fail explicitly instead of becoming silent no-ops."""
    with pytest.raises(ValueError, match="Unknown hook"):
        register_hook("page.magic", "handler", lambda **context: None)


def test_hook_failures_propagate_to_the_calling_transaction():
    """A failing synchronous hook is visible to the service caller."""

    def fail(**context):
        """Raise a deterministic error from a test callback."""
        raise RuntimeError("hook failure")

    register_hook("page.deleted", "failure", fail)
    try:
        with pytest.raises(RuntimeError, match="hook failure"):
            dispatch_hook("page.deleted", event="page.deleted")
    finally:
        unregister_hook("page.deleted", "failure")
