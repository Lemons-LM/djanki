"""Cell renderers shared by the special-page listings."""

from __future__ import annotations

from typing import Any

from django.urls import reverse

from apps.core.namespaces import namespace_name

Cell = dict[str, str]


def full_title(namespace: int, title: str) -> str:
    """Return a URL-friendly ``Namespace:Title`` key with underscores for spaces."""
    name = namespace_name(namespace)
    value = title.replace(" ", "_")
    return f"{name}:{value}" if name else value


def page_url(namespace: int, title: str) -> str:
    """Return the canonical wiki URL for a stored title."""
    return reverse("wiki-page", kwargs={"title": full_title(namespace, title)})


def text_cell(text: Any) -> Cell:
    """Return a plain-text cell."""
    return {"text": str(text)}


def number_cell(value: Any) -> Cell:
    """Return a numeric cell rendered as text."""
    return {"text": str(value)}


def datetime_cell(value: Any) -> Cell:
    """Return a compact UTC-stored datetime cell."""
    if not value:
        return {"text": ""}
    return {"text": value.strftime("%Y-%m-%d %H:%M")}


def page_cell(page: Any) -> Cell:
    """Return a cell linking to a page's primary title when it has one."""
    title = page.primary_title or f"Page {page.pk}"
    if page.primary_title:
        return {"text": title, "url": page_url(page.namespace, page.primary_title)}
    return {"text": title}


def title_cell(namespace: int, display_title: str) -> Cell:
    """Return a cell linking to a title in the given namespace."""
    return {"text": display_title, "url": page_url(namespace, display_title)}


def revision_cell(revid: int) -> Cell:
    """Return a cell linking to a revision permalink."""
    return {"text": str(revid), "url": reverse("wiki-revision", kwargs={"lookup": revid})}


def url_cell(text: str, url: str) -> Cell:
    """Return a cell linking to an arbitrary URL."""
    return {"text": text, "url": url}
