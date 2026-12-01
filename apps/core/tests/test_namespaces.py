"""Tests for title normalization and the namespace prefix rules."""

import pytest
from django.test import override_settings

from apps.core.exceptions import InvalidTitle
from apps.core.namespaces import (
    CATEGORY,
    USER,
    USER_TALK,
    is_known_namespace,
    namespaces_info,
)
from apps.core.titles import normalize_title


def test_namespace_prefix_with_space():
    """Standard space-separated prefixes route to their namespace."""
    normalized = normalize_title("User talk:Example", 0)
    assert normalized.namespace == USER_TALK
    assert normalized.display == "Example"
    assert normalized.full_title == "User talk:Example"


def test_namespace_prefix_with_underscore():
    """Underscores are interchangeable with spaces in namespace prefixes."""
    normalized = normalize_title("User_talk:Example", 0)
    assert normalized.namespace == USER_TALK
    assert normalized.display == "Example"
    assert normalized.key == normalize_title("User talk:Example", 0).key


def test_prefix_case_insensitive():
    """Prefix matching ignores case."""
    normalized = normalize_title("CATEGORY:Things", 0)
    assert normalized.namespace == CATEGORY
    assert normalized.display == "Things"


def test_namespace_case_rules_are_respected():
    """First-letter namespaces capitalize titles; case-sensitive namespaces do not."""
    assert normalize_title("category:example").display == "Example"
    assert normalize_title("user:example").display == "example"
    assert normalize_title("example", namespace=USER).display == "example"


def test_leading_colon_forces_main_namespace():
    """A leading colon escapes the default namespace."""
    normalized = normalize_title(":Category:Not a category", 14)
    assert normalized.namespace == 0


def test_unknown_prefix_stays_in_default_namespace():
    """Unrecognized prefixes remain part of the title."""
    normalized = normalize_title("Weird:Title", 0)
    assert normalized.namespace == 0
    assert normalized.display == "Weird:Title"


def test_forbidden_and_empty_titles_rejected():
    """Forbidden characters, control characters and empty strings are invalid."""
    with pytest.raises(InvalidTitle):
        normalize_title("Bad|Title")
    with pytest.raises(InvalidTitle):
        normalize_title("   ")


def test_title_character_limit():
    """A title may contain 255 characters but not 256."""
    assert len(normalize_title("a" * 255).display) == 255
    with pytest.raises(InvalidTitle, match="too long"):
        normalize_title("a" * 256)


def test_title_utf8_byte_limit():
    """The UTF-8 byte limit is enforced independently of the character limit."""
    title_at_limit = "é" * 127 + "a"
    assert len(normalize_title(title_at_limit).key.encode("utf-8")) == 255
    with pytest.raises(InvalidTitle, match="UTF-8 bytes"):
        normalize_title("é" * 128)


@override_settings(
    DJANKI_NAMESPACES={
        100: {"name": "Module", "case": "first-letter"},
        101: {"name": "Module talk", "case": "case-sensitive"},
    }
)
def test_configured_namespace_is_used_for_titles_and_registry():
    """Configured namespace names, case rules and talk pairing drive title parsing."""
    normalized = normalize_title("module_talk:example")

    assert normalized.namespace == 101
    assert normalized.display == "example"
    assert normalized.full_title == "Module talk:example"
    assert is_known_namespace(100)
    assert {entry["id"]: entry for entry in namespaces_info()}[100] == {
        "id": 100,
        "name": "Module",
        "case": "first-letter",
        "talk_namespace_id": 101,
    }


@override_settings(DJANKI_NAMESPACES={100: {"name": "Module", "case": "first-letter"}})
def test_configured_case_rule_applies_to_default_namespace():
    """A custom namespace's case rule applies even without a namespace prefix."""
    assert normalize_title("example", namespace=100).display == "Example"
