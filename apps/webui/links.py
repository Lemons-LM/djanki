"""URL helpers for browser actions that must not collide with page titles."""

from django.urls import reverse


def wiki_action_url(action: str, title: str) -> str:
    """Return ``/wiki/{title}?action={action}`` for a page action."""
    return f"{reverse('wiki-page', kwargs={'title': title})}?action={action}"


def wiki_edit_url(title: str) -> str:
    """Return the edit URL for a title."""
    return wiki_action_url("edit", title)


def wiki_history_url(title: str) -> str:
    """Return the history URL for a title."""
    return wiki_action_url("history", title)


def wiki_watch_url(title: str) -> str:
    """Return the watch-toggle URL for a title."""
    return wiki_action_url("watch", title)
