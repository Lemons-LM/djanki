"""Shared test factories for users, pages and revisions.

Tests should build domain objects through these helpers instead of hand-rolling
service calls, so fixture data stays consistent across apps.
"""

from __future__ import annotations

import itertools
from typing import Any

from django.contrib.auth import get_user_model

from apps.core.models.page import Page
from apps.core.services.content import copy_properties, default_properties
from apps.core.services.pages import create_page

UserModel = get_user_model()

_AUTHOR_SEQUENCE = itertools.count(1)


def _default_author():
    """Create a unique superuser to own factory pages."""
    return make_user(
        username=f"factory-author-{next(_AUTHOR_SEQUENCE)}",
        superuser=True,
        is_staff=True,
    )


def make_user(
    *,
    username: str = "factory-user",
    password: str = "factory-password",
    superuser: bool = False,
    **fields: Any,
):
    """Create and return a regular (or super) user."""
    create = UserModel.objects.create_superuser if superuser else UserModel.objects.create_user
    return create(username=username, password=password, **fields)


def make_page(
    *,
    title: str,
    main: str = "Factory content",
    author=None,
    namespace: int = 0,
    aliases: list[str] | None = None,
    categories: list[str] | None = None,
    content_model: str = "wikitext",
    **extra_properties: Any,
) -> Page:
    """Create and return a page with one revision.

    ``aliases``/``categories`` map into the properties slot; any further keyword
    arguments are merged into the properties object verbatim.
    """
    properties = copy_properties(default_properties(title))
    properties["titles"]["aliases"] = aliases or []
    properties["categories"] = categories or []
    properties.update(extra_properties)
    return create_page(
        title=title,
        main_content=main,
        author=author or _default_author(),
        properties=properties,
        namespace=namespace,
        content_model=content_model,
    ).value


def make_revision(page: Page, *, author=None, main: str | None = None, **kwargs: Any):
    """Create a follow-up revision for a page via the edit service.

    ``main=None`` keeps the current main slot content unchanged. The page's current
    revision author is reused when no author is given. The page pointer is refreshed
    first so repeated calls never race a stale ``base_revid``.
    """
    from apps.core.services.pages import edit_page

    page.refresh_from_db(fields=["current_revision", "revision_count"])
    current = page.current_revision
    owner = author or (current.author if current is not None else None) or _default_author()
    base_revid = page.current_revision_id
    assert base_revid is not None, "factory pages always have a current revision"
    return edit_page(
        page_id=page.pk,
        author=owner,
        base_revid=base_revid,
        main=main,
        **kwargs,
    ).value


def make_content(content_model: str, data: str):
    """Create a Content row through the canonicalization service."""
    from apps.core.services.content import get_or_create_content

    content, _ = get_or_create_content(content_model, data)
    return content
