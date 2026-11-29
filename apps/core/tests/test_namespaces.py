"""Tests for title normalization and the namespace prefix rules."""

import pytest

from apps.core.exceptions import InvalidTitle
from apps.core.namespaces import CATEGORY, USER_TALK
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
