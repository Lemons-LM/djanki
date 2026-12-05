"""Browser-facing history, revision, recent-changes and search routes."""

from __future__ import annotations

from django.core.paginator import Paginator
from django.http import (
    Http404,
    HttpResponse,
    HttpResponseForbidden,
    HttpResponsePermanentRedirect,
)
from django.shortcuts import render
from django.urls import reverse

from apps.core.constants import ContentModel, SlotRole
from apps.core.exceptions import (
    InvalidRevisionSlug,
    InvalidTitle,
    PageNotFound,
    PermissionDenied as CorePermissionDenied,
    RedirectLoop,
    RevisionNotFound,
)
from apps.core.models import SiteConfig
from apps.core.models.revision import Revision
from apps.core.permissions import can, can_review_suppressed
from apps.core.namespaces import CATEGORY
from apps.core.selectors import page_history, visible_pages
from apps.core.services.parser import render_markdown_text, render_wikitext
from apps.core.services.revisions import get_revision_state, resolve_revision
from apps.core.services.titles import resolve_title
from apps.file.services.files import image_url_map
from apps.webui.links import wiki_edit_url, wiki_history_url
from apps.property.selectors import category_members
from apps.user.services.watchlist import watchlist_pages
from apps.search.services.index import search_documents, search_snippet
from apps.template.services.transclusion import expand_templates


def home_view(request) -> HttpResponse:
    """Render the site home: what this wiki is, and where to start reading.

    The home is a hub, not an index. It names the site, offers the one thing a
    reader most often needs first (search), points at the main page when the
    wiki has one, and shows what changed lately. The complete page list is a
    special page, because browsing everything is a different job from arriving.
    """
    if not can(request.user, "read"):
        raise Http404

    site = SiteConfig.get_solo()
    main_page_url = None
    try:
        resolution = resolve_title("Main Page")
    except (InvalidTitle, PageNotFound, RedirectLoop):
        resolution = None
    if resolution is not None and can(request.user, "read", resolution.page):
        main_page_url = _page_url(resolution.page)

    visible = visible_pages(request.user)
    recent_revisions = (
        Revision.objects.filter(
            page_id__in=visible.values("pk"),
            deleted=False,
            suppressed=False,
        )
        .select_related("page", "author")
        .order_by("-created_at", "-pk")[:8]
    )
    rows = [
        {
            "revision": revision,
            "page_url": _page_url(revision.page),
            "revision_url": reverse("wiki-revision", kwargs={"lookup": revision.pk}),
        }
        for revision in recent_revisions
    ]
    return render(
        request,
        "webui/home.html",
        {
            "site_name": site.site_name,
            "main_page_url": main_page_url,
            "rows": rows,
            "page_count": visible.count(),
            "revision_count": Revision.objects.filter(
                page_id__in=visible.values("pk"),
                deleted=False,
            ).count(),
        },
    )


def history_view(request, title: str) -> HttpResponse:
    """List a page's revisions, newest first, hiding suppressed ones from readers."""
    try:
        resolution = resolve_title(title)
    except (InvalidTitle, PageNotFound, RedirectLoop) as exc:
        raise Http404 from exc

    page = resolution.page
    if not can(request.user, "read", page):
        raise Http404

    canonical_title = _full_title(
        resolution.canonical_binding.namespace,
        resolution.canonical_binding.display_title,
    )
    if resolution.is_alias or resolution.is_redirect:
        return HttpResponsePermanentRedirect(wiki_history_url(canonical_title))

    revisions = page_history(page)
    if not can_review_suppressed(request.user):
        revisions = revisions.filter(suppressed=False)
    page_obj = Paginator(revisions, 50).get_page(request.GET.get("page"))
    rows = [
        {
            "revision": revision,
            "revision_url": reverse("wiki-revision", kwargs={"lookup": revision.pk}),
        }
        for revision in page_obj
    ]
    return render(
        request,
        "webui/history.html",
        {"title": canonical_title, "page": page, "rows": rows, "page_obj": page_obj},
    )


def revision_view(request, lookup: str) -> HttpResponse:
    """Render one revision permalink with its metadata and rendered main slot."""
    try:
        revision = resolve_revision(lookup)
    except (InvalidRevisionSlug, RevisionNotFound) as exc:
        raise Http404 from exc

    page = revision.page
    if not can(request.user, "read", page):
        raise Http404
    if revision.suppressed and not can_review_suppressed(request.user):
        raise Http404

    state = get_revision_state(revision)
    page_title = page.primary_title or f"Page {page.pk}"
    main_slot = state[SlotRole.MAIN]
    main_text = expand_templates(
        main_slot.text,
        user=request.user,
        context_title=_full_title(page.namespace, page_title),
    )
    images = image_url_map(main_text)
    content = (
        render_markdown_text(main_text, image_map=images)
        if main_slot.content_model == ContentModel.MARKDOWN
        else render_wikitext(main_text, image_map=images)
    )
    page_title = page.primary_title or f"Page {page.pk}"
    return render(
        request,
        "webui/revision.html",
        {
            "title": page_title,
            "revision": revision,
            "content": content,
            "page_url": _page_url(page),
            "history_url": wiki_history_url(_full_title(page.namespace, page_title)),
        },
    )


def recent_changes_view(request) -> HttpResponse:
    """Render the newest visible page revisions."""
    revisions = Revision.objects.filter(
        page_id__in=visible_pages(request.user).values("pk"),
        deleted=False,
        suppressed=False,
    ).select_related("page", "author")
    page_obj = Paginator(revisions.order_by("-created_at", "-pk"), 50).get_page(
        request.GET.get("page")
    )
    rows = [
        {
            "revision": revision,
            "page_url": _page_url(revision.page),
            "revision_url": reverse("wiki-revision", kwargs={"lookup": revision.pk}),
        }
        for revision in page_obj
    ]
    return render(
        request,
        "webui/recent_changes.html",
        {"rows": rows, "page_obj": page_obj},
    )


def search_view(request) -> HttpResponse:
    """Render the search form and, when ``q`` is present, the result list."""
    query = (request.GET.get("q") or "").strip()
    results = []
    page_obj = None
    if query:
        try:
            documents = search_documents(query=query, user=request.user)
        except CorePermissionDenied:
            return HttpResponseForbidden("You do not have permission to search this wiki.")
        page_obj = Paginator(documents, 50).get_page(request.GET.get("page"))
        results = [
            {
                "document": document,
                "snippet": search_snippet(document, query),
                "page_url": reverse("wiki-page", kwargs={"title": document.title}),
            }
            for document in page_obj
        ]
    return render(
        request,
        "webui/search.html",
        {"query": query, "results": results, "page_obj": page_obj},
    )


def _full_title(namespace: int, title: str) -> str:
    """Return a title with its namespace prefix, matching the page route."""
    from apps.core.namespaces import namespace_name

    name = namespace_name(namespace)
    return f"{name}:{title}" if name else title


def _page_url(page) -> str:
    """Return the canonical page URL for a stored page."""
    title = page.primary_title or f"Page {page.pk}"
    return reverse(
        "wiki-page",
        kwargs={"title": _full_title(page.namespace, title)},
    )


def watchlist_view(request) -> HttpResponse:
    """Render the caller's watchlist."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden("Sign in to view your watchlist")
    page_obj = Paginator(watchlist_pages(request.user), 50).get_page(request.GET.get("page"))
    rows = [
        {"page_url": _page_url(page), "title": page.primary_title or f"Page {page.pk}"}
        for page in page_obj
    ]
    return render(
        request,
        "webui/watchlist.html",
        {"rows": rows, "page_obj": page_obj},
    )


def category_view(request, normalized) -> HttpResponse:
    """Render a category page with its visible members."""
    bindings = category_members(
        normalized.key,
        namespace=CATEGORY,
        hide_suppressed_revisions=not can_review_suppressed(request.user),
    )
    rows = [
        {
            "page_url": _page_url(binding.page),
            "title": binding.page.primary_title or f"Page {binding.page_id}",
        }
        for binding in bindings
    ]
    return render(
        request,
        "webui/category.html",
        {
            "title": normalized.full_title,
            "rows": rows,
            "edit_url": wiki_edit_url(normalized.full_title),
        },
    )
