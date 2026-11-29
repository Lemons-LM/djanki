"""Tests for the content garbage-collection command."""

import pytest
from django.core.management import call_command

from apps.core.models.content import Content

pytestmark = pytest.mark.django_db


class _Quiet:
    """Stdout stand-in that swallows command output."""

    def write(self, message: str) -> None:
        """Discard one output line."""


def test_gc_keeps_referenced_content(user, page):
    """Content referenced by any slot survives the sweep."""
    before = list(Content.objects.values_list("pk", flat=True))
    call_command("gc_content", stdout=_Quiet())
    assert list(Content.objects.values_list("pk", flat=True)) == before


def test_gc_removes_orphans(user):
    """Unreferenced content rows are deleted; --check deletes nothing."""
    orphan = Content.objects.create(
        content_model="wikitext",
        data="never referenced",
        sha1="0" * 40,
        size=15,
    )

    call_command("gc_content", "--check", stdout=_Quiet())
    assert Content.objects.filter(pk=orphan.pk).exists()

    call_command("gc_content", stdout=_Quiet())
    assert not Content.objects.filter(pk=orphan.pk).exists()
