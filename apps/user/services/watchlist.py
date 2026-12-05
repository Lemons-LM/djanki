"""Watchlist services."""

from __future__ import annotations

from apps.core.models.page import Page
from apps.core.selectors import visible_pages
from apps.user.models import Watch


def watch_page(*, user, page: Page) -> bool:
    """Add a page to ``user``'s watchlist; return whether it was added."""
    _, created = Watch.objects.get_or_create(user=user, page=page)
    return created


def unwatch_page(*, user, page: Page) -> bool:
    """Remove a page from ``user``'s watchlist; return whether a row was removed."""
    removed, _ = Watch.objects.filter(user=user, page=page).delete()
    return removed > 0


def is_watching(*, user, page: Page) -> bool:
    """Return whether ``user`` watches ``page``."""
    if not getattr(user, "is_authenticated", False):
        return False
    return Watch.objects.filter(user=user, page=page).exists()


def watchlist_pages(user):
    """Return visible pages on ``user``'s watchlist, newest page update first."""
    if not getattr(user, "is_authenticated", False):
        return Page.objects.none()
    return visible_pages(user).filter(watches__user=user).distinct()


__all__ = ["is_watching", "unwatch_page", "watch_page", "watchlist_pages"]
