"""Tests for the link and external-link projections."""

import pytest

from apps.core.models.link_binding import ExternalLinkBinding, LinkBinding
from apps.core.services.links import rebuild_link_bindings
from tests.factories import make_page, make_revision

pytestmark = pytest.mark.django_db


def test_wikitext_revision_records_links_and_transclusions(user):
    """A wikitext revision projects links and transclusions separately."""
    page = make_page(title="Source", main="See [[Target]] and {{Tpl}}.", author=user)
    rows = set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True).values_list(
            "kind", "namespace", "normalized_title"
        )
    )
    assert rows == {("link", 0, "target"), ("transclusion", 10, "tpl")}


def test_link_targets_are_canonicalized(user):
    """Fragments, leading colons and the Image alias are canonicalized."""
    page = make_page(
        title="Canon", main="[[Foo#Bar]] [[:Category:Cat]] [[Image:Pic.png]]", author=user
    )
    rows = set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True).values_list(
            "kind", "namespace", "normalized_title"
        )
    )
    assert rows == {("link", 0, "foo"), ("link", 14, "cat"), ("link", 6, "pic.png")}


def test_markdown_revision_records_links_and_external_links(user):
    """Markdown pages project wiki links, transclusions and external links."""
    page = make_page(
        title="Md",
        main="[[Foo]] {{Bar}} [site](https://example.com) ![i](https://img.example/x.png)",
        author=user,
        content_model="markdown",
    )
    assert set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True).values_list(
            "kind", "normalized_title"
        )
    ) == {("link", "foo"), ("transclusion", "bar")}
    assert list(
        ExternalLinkBinding.objects.filter(source_page=page, released_at__isnull=True).values_list(
            "url", flat=True
        )
    ) == ["https://example.com"]


def test_new_revision_releases_removed_links(user):
    """Removed references are released instead of deleted."""
    page = make_page(title="Edit Me", main="[[Old]]", author=user)
    make_revision(page, main="[[New]]")
    active = set(
        LinkBinding.objects.filter(source_page=page, released_at__isnull=True).values_list(
            "normalized_title", flat=True
        )
    )
    assert active == {"new"}
    assert LinkBinding.objects.filter(
        source_page=page, normalized_title="old", released_at__isnull=False
    ).exists()


def test_rebuild_check_reports_drift(user):
    """Check mode reports missing rows without writing."""
    page = make_page(title="Drift", main="[[Gone]]", author=user)
    LinkBinding.objects.filter(source_page=page).delete()
    report = rebuild_link_bindings(check_only=True)
    assert report.drift == 1
    assert not LinkBinding.objects.filter(source_page=page).exists()
