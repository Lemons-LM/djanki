"""Tests for the link and external-link projections."""

import pytest
from django.core.management import call_command

from apps.core.models.link_binding import ExternalLinkBinding, LinkBinding
from apps.core.services.links import rebuild_link_bindings
from apps.core.services.pages import delete_page, restore_page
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


def test_leading_colon_transclusion_forces_main_namespace(user):
    """``{{:Shared}}`` transcludes a main-namespace page, not a template."""
    page = make_page(title="Colon Source", main="{{:Shared Page}}", author=user)
    assert LinkBinding.objects.filter(
        source_page=page,
        kind="transclusion",
        namespace=0,
        normalized_title="shared page",
    ).exists()


def test_overlong_external_urls_are_skipped(user):
    """URLs beyond the column and index budget do not reach the projection."""
    long_url = "https://example.com/" + "a" * 3000
    page = make_page(
        title="Long Url",
        main=f"[x]({long_url})",
        author=user,
        content_model="markdown",
    )
    assert not ExternalLinkBinding.objects.filter(source_page=page).exists()

    cjk_url = "https://例子.example/" + "例" * 1000
    page = make_page(
        title="CJK Url",
        main=f"[x]({cjk_url})",
        author=user,
        content_model="markdown",
    )
    assert not ExternalLinkBinding.objects.filter(source_page=page).exists()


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


def test_delete_releases_links_and_restore_recreates_them(user):
    """Soft delete releases references; restore resynchronizes them."""
    page = make_page(title="Lifecycle", main="[[Kept]]", author=user)
    assert page.current_revision_id is not None
    delete_page(page_id=page.pk, author=user, base_revid=page.current_revision_id)
    assert not LinkBinding.objects.filter(source_page=page, released_at__isnull=True).exists()

    page.refresh_from_db()
    assert page.current_revision_id is not None
    restore_page(page_id=page.pk, author=user, base_revid=page.current_revision_id)
    assert LinkBinding.objects.filter(source_page=page, released_at__isnull=True).exists()


def test_rebuild_command_check_reports_drift(user, capsys):
    """The management command prints the report including drift."""
    page = make_page(title="Command", main="[[One]]", author=user)
    LinkBinding.objects.filter(source_page=page).delete()
    call_command("rebuild_link_bindings", "--check")
    output = capsys.readouterr().out
    assert "drift=1" in output


def test_rebuild_check_reports_stale_deleted_page_bindings(user):
    """Check mode counts active bindings on deleted pages as drift."""
    page = make_page(title="Stale Deleted", main="[[Stale]]", author=user)
    assert page.current_revision_id is not None
    delete_page(page_id=page.pk, author=user, base_revid=page.current_revision_id)
    LinkBinding.objects.filter(source_page=page).update(released_at=None)
    assert rebuild_link_bindings(check_only=True).drift == 1
