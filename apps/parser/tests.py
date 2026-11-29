"""Tests for the wikitext engine and the core parser boundary."""

from apps.core.services.parser import parser_is_configured, parse_wikitext
from apps.parser.engine import RegexWikitextParser


def test_redirect_extraction_variants():
    """English, Chinese, colon and case variants all resolve to a target."""
    parser = RegexWikitextParser()
    assert parser.parse("#REDIRECT [[Foo]]").redirect_target == "Foo"
    assert parser.parse("#redirect [[Foo]]").redirect_target == "Foo"
    assert parser.parse("#重定向 [[Foo]]").redirect_target == "Foo"
    assert parser.parse("#REDIRECT: [[Foo]]").redirect_target == "Foo"
    assert parser.parse("  #redirect [[Foo Bar]]").redirect_target == "Foo Bar"


def test_redirect_requires_first_line():
    """A directive that is not at the top of the document is plain text."""
    parser = RegexWikitextParser()
    assert parser.parse("Intro\n#REDIRECT [[Foo]]").redirect_target is None


def test_link_extraction():
    """Links lose their captions and surrounding spaces; empty targets are dropped."""
    parser = RegexWikitextParser()
    parsed = parser.parse("See [[Foo]] and [[Bar|the bar]] then [[ Baz ]]")
    assert parsed.link_targets == ["Foo", "Bar", "Baz"]


def test_normal_page_has_no_redirect():
    """Regular content parses without a redirect target."""
    parser = RegexWikitextParser()
    parsed = parser.parse("Hello [[World]]")
    assert parsed.redirect_target is None
    assert parsed.link_targets == ["World"]


def test_boundary_dispatches_to_registered_parser():
    """core's parse_wikitext dispatches to the parser app implementation."""
    assert parser_is_configured()
    parsed = parse_wikitext("#REDIRECT [[Boundary Page]]")
    assert parsed.redirect_target == "Boundary Page"
