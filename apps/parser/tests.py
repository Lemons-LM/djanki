"""Tests for the wikitext engine, the parser boundary and the v1 contract."""

import pytest

from apps.core.services.parser import (
    ParsedWikitext,
    parser_is_configured,
    parse_wikitext,
    register_wikitext_parser,
)
from apps.parser.conformance import (
    CONTRACT_VERSION,
    assert_parser_conformance,
    check_parser_conformance,
    load_conformance_cases,
)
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


def test_template_target_extraction():
    """Template names are extracted without their parameters."""
    parsed = RegexWikitextParser().parse("{{Greeting|name=World}} and {{:Shared}}")
    assert parsed.template_targets == ["Greeting", ":Shared"]
    assert RegexWikitextParser().parse("{{{name|World}}}").template_targets == []


def test_nested_template_targets_are_extracted_without_parameter_names():
    """Nested calls inside arguments are indexed, while parameters are not."""
    parsed = RegexWikitextParser().parse(
        "{{Wrapper|{{Greeting|{{{name|World}}}}}}} and {{{fallback|{{Default}}}}}"
    )
    assert parsed.template_targets == ["Wrapper", "Greeting", "Default"]


def test_boundary_dispatches_to_registered_parser():
    """core's parse_wikitext dispatches to the parser app implementation."""
    assert parser_is_configured()
    parsed = parse_wikitext("#REDIRECT [[Boundary Page]]")
    assert parsed.redirect_target == "Boundary Page"


class ContractFixtureParser:
    """A stub replacement that replays the checked-in contract responses.

    It implements no parsing at all: it proves that the contract is expressed by
    the fixture and the protocol, not by the regex engine's internals.
    """

    def __init__(self) -> None:
        self._responses = {case.wikitext: case.expected for case in load_conformance_cases()}

    def parse(self, wikitext: str) -> ParsedWikitext:
        """Return the fixture response, or an empty result for unknown input."""
        return self._responses.get(wikitext, ParsedWikitext())


class BrokenParser:
    """An implementation that satisfies the protocol but not the contract."""

    def parse(self, wikitext: str) -> ParsedWikitext:
        """Return an empty result regardless of the input."""
        return ParsedWikitext()


class ExplodingParser:
    """An implementation that raises instead of returning a result."""

    def parse(self, wikitext: str) -> ParsedWikitext:
        """Fail on every input."""
        raise RuntimeError("boom")


def test_contract_cases_are_versioned_and_named_uniquely():
    """The checked-in fixture declares the expected contract version and unique cases."""
    cases = load_conformance_cases()
    assert CONTRACT_VERSION == 1
    assert len(cases) >= 10
    names = [case.name for case in cases]
    assert len(names) == len(set(names))
    assert all(case.wikitext is not None for case in cases)


def test_regex_engine_passes_the_v1_conformance_suite():
    """The in-process engine is the reference implementation of contract v1."""
    assert check_parser_conformance(RegexWikitextParser()) == []
    assert_parser_conformance(RegexWikitextParser())


def test_contract_is_engine_neutral_and_dispatchable():
    """A different implementation can be registered behind the same boundary and pass."""
    original = RegexWikitextParser()
    try:
        register_wikitext_parser(ContractFixtureParser())
        assert parse_wikitext("#REDIRECT [[Foo]]").redirect_target == "Foo"
        assert check_parser_conformance(ContractFixtureParser()) == []
    finally:
        register_wikitext_parser(original)


def test_conformance_suite_rejects_a_nonconforming_parser():
    """The suite is not vacuous: a protocol-compliant but wrong parser fails."""
    failures = check_parser_conformance(BrokenParser())
    assert failures
    with pytest.raises(AssertionError, match="parser conformance failures"):
        assert_parser_conformance(BrokenParser())


def test_conformance_suite_reports_exceptions_without_aborting():
    """A raising implementation is reported, and later cases still run."""
    failures = check_parser_conformance(ExplodingParser())
    assert len(failures) == len(load_conformance_cases())
    assert all("RuntimeError: boom" in failure for failure in failures)
