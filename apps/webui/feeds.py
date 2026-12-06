"""Syndication feed for recent changes."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.contrib.syndication.views import Feed
from django.urls import reverse

from apps.core.models.revision import Revision
from apps.core.selectors import visible_pages


class RecentChangesFeed(Feed):
    """RSS feed of the newest revisions visible to an anonymous reader."""

    title = "Djanki recent changes"
    link = "/recent-changes/"
    description = "Newest page saves across the wiki."

    def items(self):
        """Return the newest 50 visible revisions."""
        page_ids = visible_pages(AnonymousUser()).values("pk")
        return (
            Revision.objects.filter(
                page_id__in=page_ids,
                deleted=False,
                suppressed=False,
            )
            .select_related("page")
            .order_by("-created_at", "-pk")[:50]
        )

    def item_title(self, item):
        """Return the page title for one feed item."""
        return item.page.primary_title or f"Page {item.page_id}"

    def item_description(self, item):
        """Return the edit summary as the item description."""
        return item.comment or ""

    def item_link(self, item):
        """Link one item to its revision permalink."""
        return reverse("wiki-revision", kwargs={"lookup": item.pk})

    def item_pubdate(self, item):
        """Return the revision timestamp."""
        return item.created_at
