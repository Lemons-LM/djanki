"""Page-related special-page listings."""

from __future__ import annotations

from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.utils import timezone

from apps.core.models.link_binding import LinkBinding
from apps.core.models.page import Page
from apps.core.models.title_binding import TitleBinding
from apps.core.selectors import active_primary_bindings_prefetch
from apps.special.services.cells import datetime_cell, page_cell, text_cell
from apps.special.services.listings import Column, Listing, Param
from apps.user.models.block import Block

NEW_PAGES = Listing(
    slug="new-pages",
    title="New pages",
    description="Newest live pages, most recent first.",
    section="pages",
    columns=(
        Column("title", "Title", "page"),
        Column("created", "Created", "datetime"),
    ),
    source=lambda request, params: (
        Page.objects.filter(is_deleted=False)
        .select_related("current_revision")
        .prefetch_related(active_primary_bindings_prefetch())
        .order_by("-created_at", "-pk")
    ),
    row=lambda page: [page_cell(page), datetime_cell(page.created_at)],
)


def _broken_redirects(request, params):
    """Return live redirects whose target is deleted, self, or has no active title."""
    active_primary = TitleBinding.objects.filter(
        page_id=OuterRef("redirect_target_id"),
        is_primary=True,
        released_at__isnull=True,
    )
    return (
        Page.objects.filter(is_deleted=False, redirect_target__isnull=False)
        .filter(
            Q(redirect_target__is_deleted=True)
            | Q(redirect_target_id=F("pk"))
            | ~Exists(active_primary)
        )
        .select_related("redirect_target")
        .prefetch_related(active_primary_bindings_prefetch())
        .order_by("pk")
    )


BROKEN_REDIRECTS = Listing(
    slug="broken-redirects",
    title="Broken redirects",
    description="Redirects whose target is missing or deleted.",
    section="maintenance",
    columns=(
        Column("redirect", "Redirect", "page"),
        Column("target", "Target", "title"),
    ),
    source=_broken_redirects,
    row=lambda page: [
        page_cell(page),
        text_cell(
            page.redirect_target.primary_title
            if page.redirect_target and page.redirect_target.primary_title
            else "missing"
        ),
    ],
)


def _lonely_pages(request, params):
    """Return live main-namespace pages with no inbound link."""
    page_key = Subquery(
        TitleBinding.objects.filter(
            page_id=OuterRef("pk"),
            is_primary=True,
            released_at__isnull=True,
        ).values("normalized_title")[:1]
    )
    inbound = LinkBinding.objects.filter(
        kind=LinkBinding.KIND_LINK,
        namespace=OuterRef("namespace"),
        normalized_title=OuterRef("key"),
        released_at__isnull=True,
        source_page__is_deleted=False,
    ).exclude(source_page_id=OuterRef("pk"))
    return (
        Page.objects.filter(
            is_deleted=False,
            namespace=0,
            redirect_target__isnull=True,
        )
        .annotate(key=page_key)
        .filter(key__isnull=False)
        .annotate(has_inbound=Exists(inbound))
        .filter(has_inbound=False)
        .prefetch_related(active_primary_bindings_prefetch())
        .order_by("pk")
    )


LONELY_PAGES = Listing(
    slug="lonely-pages",
    title="Lonely pages",
    description="Pages that no other page links to.",
    section="maintenance",
    columns=(
        Column("title", "Title", "page"),
        Column("created", "Created", "datetime"),
    ),
    source=_lonely_pages,
    row=lambda page: [page_cell(page), datetime_cell(page.created_at)],
)


def _block_target(block: Block) -> str:
    """Return the human-readable block target."""
    if block.target is not None:
        return block.target.username
    if block.target_ip:
        return block.target_ip
    return block.target_range


def _active_blocks(request, params):
    """Return active blocks, optionally filtered by target kind or autoblock."""
    now = timezone.now()
    queryset = Block.objects.filter(
        is_deleted=False,
        unblocked_at__isnull=True,
        start_at__lte=now,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
    target = params.get("target", "")
    if target == "user":
        queryset = queryset.filter(target__isnull=False)
    elif target == "ip":
        queryset = queryset.filter(target_ip__isnull=False)
    elif target == "range":
        queryset = queryset.exclude(target_range="")
    if params.get("autoblock") == "1":
        queryset = queryset.filter(autoblock=True)
    return queryset.select_related("target").order_by("-start_at", "-pk")


BLOCKS = Listing(
    slug="blocks",
    title="Active blocks",
    description="User, IP and range blocks currently in force.",
    section="users",
    columns=(
        Column("target", "Target", "text"),
        Column("reason", "Reason", "text"),
        Column("issuer", "Issued by", "text"),
        Column("start", "Start", "datetime"),
        Column("expiry", "Expiry", "datetime"),
    ),
    source=_active_blocks,
    row=lambda block: [
        text_cell(_block_target(block)),
        text_cell(block.reason or "—"),
        text_cell(block.blocked_by_name or "—"),
        datetime_cell(block.start_at),
        datetime_cell(block.expires_at) if block.expires_at else text_cell("indefinite"),
    ],
    params=(
        Param("target", "Target"),
        Param("autoblock", "Autoblock", max_length=1),
    ),
)


CATALOG: dict[str, Listing] = {
    NEW_PAGES.slug: NEW_PAGES,
    BROKEN_REDIRECTS.slug: BROKEN_REDIRECTS,
    LONELY_PAGES.slug: LONELY_PAGES,
    BLOCKS.slug: BLOCKS,
}
"""Listings owned by this module, keyed by route slug."""
