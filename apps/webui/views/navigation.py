"""Browser-facing history, revision, recent-changes and search routes."""

from __future__ import annotations

import re
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import (
    Exists,
    ExpressionWrapper,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
)
from django.db.models.functions import Coalesce
from django.http import (
    Http404,
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotAllowed,
    HttpResponsePermanentRedirect,
    HttpResponseRedirect,
)
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext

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
from apps.core.models.slot import RevisionSlot
from apps.core.namespaces import CATEGORY, namespaces_info
from apps.core.permissions import can, can_review_suppressed
from apps.core.selectors import active_primary_bindings_prefetch, page_history, visible_pages
from apps.core.services.parser import render_markdown_text, render_wikitext
from apps.core.services.patrol import patrol_revision
from apps.core.services.revisions import get_revision_state, resolve_revision
from apps.core.services.titles import resolve_title
from apps.file.services.files import image_url_map
from apps.user.models import Watch
from apps.user.services.preferences import (
    recent_changes_defaults,
    touch_recent_changes_visit,
    watchlist_defaults,
)
from apps.user.services.watchlist import watchlist_pages
from apps.interface.services.messages import ui
from apps.webui.links import wiki_edit_url, wiki_history_url
from apps.property.selectors import category_members
from apps.search.services.index import search_documents, search_snippet
from apps.template.services.transclusion import expand_templates
from common.hooks import apply_filters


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
    content = str(
        apply_filters(
            "render.html",
            content,
            page=page,
            content_model=main_slot.content_model,
        )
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


def _int_param(request, name: str, default: int, minimum: int, maximum: int) -> int:
    """Return a bounded integer query parameter, or ``default``."""
    raw = request.GET.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(value, maximum))


def _flag_param(request, name: str, default: bool) -> bool:
    """Read a MediaWiki-style boolean flag (``0``/``false`` turns it off)."""
    if name not in request.GET:
        return default
    return request.GET.get(name, "").strip().lower() not in {"0", "false", "no", "off", ""}


def _namespace_ids(request) -> list[int]:
    """Parse one or more namespace ids separated by commas or semicolons."""
    raw = request.GET.get("namespace", "")
    return sorted({int(part) for part in re.split(r"[;,]", raw) if part.strip().isdigit()})


def _annotate_byte_change(queryset):
    """Annotate main-slot size and the delta against the parent revision."""
    main_size = Subquery(
        RevisionSlot.objects.filter(
            revision=OuterRef("pk"),
            role=SlotRole.MAIN,
        ).values(
            "content__size"
        )[:1],
        output_field=IntegerField(),
    )
    parent_size = Subquery(
        RevisionSlot.objects.filter(
            revision_id=OuterRef("parent_revision_id"),
            role=SlotRole.MAIN,
        ).values("content__size")[:1],
        output_field=IntegerField(),
    )
    return queryset.annotate(main_size=main_size, parent_size=parent_size).annotate(
        byte_change=ExpressionWrapper(
            Coalesce(F("main_size"), Value(0), output_field=IntegerField())
            - Coalesce(F("parent_size"), Value(0), output_field=IntegerField()),
            output_field=IntegerField(),
        )
    )


def _revision_rows(revisions) -> list[dict]:
    """Build recent-changes rows with page, diff, history and author links."""
    rows: list[dict] = []
    for revision in revisions:
        page = revision.page
        title = page.primary_title or ""
        page_url = _page_url(page) if title else None
        author_name = revision.author_name or revision.author_ip or ""
        rows.append(
            {
                "revision": revision,
                "page_url": page_url,
                "page_title": title or f"Page {page.pk}",
                "revision_url": reverse("wiki-revision", kwargs={"lookup": revision.pk}),
                "diff_url": f"{page_url}?diff=prev&oldid={revision.pk}" if page_url else None,
                "history_url": (
                    wiki_history_url(_full_title(page.namespace, title)) if title else None
                ),
                "author_name": author_name,
                "author_is_ip": bool(revision.author_ip and not revision.author_id),
                "byte_change": getattr(revision, "byte_change", 0),
                "is_new": revision.parent_revision_id is None,
                "watched": bool(getattr(revision, "watched", False)),
            }
        )
    return rows


def recent_changes_view(request) -> HttpResponse:
    """Render recent changes with MediaWiki-style filters and row details."""
    defaults = recent_changes_defaults(request.user)
    days = _int_param(request, "days", defaults["days"], 1, 3650)
    limit = _int_param(request, "limit", defaults["limit"], 1, 500)
    namespace_ids = _namespace_ids(request)
    hide_minor = _flag_param(request, "hideminor", defaults["hide_minor"])
    hide_bots = _flag_param(request, "hidebots", defaults["hide_bots"])
    hide_anons = _flag_param(request, "hideanons", defaults["hide_anons"])
    hide_logged_in = _flag_param(request, "hideliu", False)
    hide_myself = _flag_param(request, "hidemyself", defaults["hide_myself"])
    hide_patrolled = _flag_param(request, "hidepatrolled", defaults["hide_patrolled"])
    user_filter = (request.GET.get("user") or "").strip()
    since_last = (
        request.GET.get("since") == "last"
        and request.user.is_authenticated
        and defaults["last_visit"] is not None
    )

    queryset = Revision.objects.filter(
        page_id__in=visible_pages(request.user).values("pk"),
        deleted=False,
        suppressed=False,
        created_at__gte=timezone.now() - timedelta(days=days),
    ).select_related("page", "author")
    if namespace_ids:
        queryset = queryset.filter(page__namespace__in=namespace_ids)
    if user_filter:
        queryset = queryset.filter(
            Q(author__username__iexact=user_filter)
            | Q(author_name__iexact=user_filter)
            | Q(author_ip=user_filter)
        )
    if hide_minor:
        queryset = queryset.filter(minor=False)
    if hide_bots:
        queryset = queryset.filter(bot=False)
    if hide_anons:
        queryset = queryset.filter(author__isnull=False)
    if hide_logged_in:
        queryset = queryset.filter(author__isnull=True)
    if hide_myself and request.user.is_authenticated:
        queryset = queryset.exclude(author=request.user)
    if hide_patrolled:
        queryset = queryset.filter(patrolled=False)
    if since_last:
        queryset = queryset.filter(created_at__gt=defaults["last_visit"])

    queryset = _annotate_byte_change(queryset).prefetch_related(
        active_primary_bindings_prefetch("page__title_bindings")
    )
    if request.user.is_authenticated:
        queryset = queryset.annotate(
            watched=Exists(Watch.objects.filter(user=request.user, page_id=OuterRef("page_id")))
        )
    page_obj = Paginator(queryset.order_by("-created_at", "-pk"), limit).get_page(
        request.GET.get("page")
    )
    rows = _revision_rows(page_obj)

    if request.user.is_authenticated:
        touch_recent_changes_visit(request.user)

    page_params = request.GET.copy()
    page_params.pop("page", None)

    active_filter_count = sum(
        [
            bool(hide_minor),
            bool(hide_bots),
            bool(hide_anons),
            bool(hide_logged_in),
            bool(hide_myself),
            bool(hide_patrolled),
            bool(user_filter),
            bool(namespace_ids),
        ]
    )
    namespace_choices = [
        {"id": namespace["id"], "name": gettext(namespace["name"])}
        for namespace in namespaces_info()
    ]

    return render(
        request,
        "webui/recent_changes.html",
        {
            "page_query": f"&{page_params.urlencode()}" if page_params else "",
            "rows": rows,
            "page_obj": page_obj,
            "filters": {
                "days": days,
                "limit": limit,
                "namespace": ",".join(str(value) for value in namespace_ids),
                "user": user_filter,
                "hide_minor": hide_minor,
                "hide_bots": hide_bots,
                "hide_anons": hide_anons,
                "hide_logged_in": hide_logged_in,
                "hide_myself": hide_myself,
                "hide_patrolled": hide_patrolled,
            },
            "days_options": sorted({1, 3, 7, 14, 30, 90, 365, days}),
            "limit_options": sorted({20, 50, 100, 250, 500, limit}),
            "selected_namespace": namespace_ids[0] if len(namespace_ids) == 1 else None,
            "active_filter_count": active_filter_count,
            "namespaces": namespace_choices,
            "can_patrol": can(request.user, "patrol"),
            "since_last": since_last,
            "last_visit": defaults["last_visit"],
        },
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
            return HttpResponseForbidden(ui("You do not have permission to search this wiki."))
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
    """Render recent changes to the caller's watched pages."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden(ui("Sign in to view your watchlist"))
    preferences = watchlist_defaults(request.user)
    days = _int_param(request, "days", preferences["days"], 1, 3650)
    limit = _int_param(request, "limit", preferences["limit"], 1, 500)
    hide_minor = _flag_param(request, "hideminor", preferences["hide_minor"])
    hide_bots = _flag_param(request, "hidebots", preferences["hide_bots"])

    queryset = Revision.objects.filter(
        page_id__in=watchlist_pages(request.user).values("pk"),
        deleted=False,
        suppressed=False,
        created_at__gte=timezone.now() - timedelta(days=days),
    ).select_related("page", "author")
    if hide_minor:
        queryset = queryset.filter(minor=False)
    if hide_bots:
        queryset = queryset.filter(bot=False)
    queryset = _annotate_byte_change(queryset).prefetch_related(
        active_primary_bindings_prefetch("page__title_bindings")
    )
    page_obj = Paginator(queryset.order_by("-created_at", "-pk"), limit).get_page(
        request.GET.get("page")
    )
    rows = _revision_rows(page_obj)
    for row in rows:
        row["watched"] = True
    page_params = request.GET.copy()
    page_params.pop("page", None)
    return render(
        request,
        "webui/watchlist.html",
        {
            "rows": rows,
            "page_obj": page_obj,
            "has_watched_pages": watchlist_pages(request.user).exists(),
            "page_query": f"&{page_params.urlencode()}" if page_params else "",
            "filters": {
                "days": days,
                "limit": limit,
                "hide_minor": hide_minor,
                "hide_bots": hide_bots,
            },
        },
    )


def patrol_revision_view(request, revision_id: int) -> HttpResponse:
    """Mark one revision patrolled from the browser."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    if not request.user.is_authenticated or not can(request.user, "patrol"):
        return HttpResponseForbidden(ui("You may not patrol revisions."))
    try:
        patrol_revision(revision_id=revision_id, actor=request.user)
    except RevisionNotFound as exc:
        raise Http404 from exc
    target = request.POST.get("next") or reverse("wiki-recent-changes")
    if not url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        target = reverse("wiki-recent-changes")
    return HttpResponseRedirect(target)


def watchlist_pages_view(request) -> HttpResponse:
    """Render the plain list of watched pages."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden(ui("Sign in to view your watchlist"))
    page_obj = Paginator(watchlist_pages(request.user), 50).get_page(request.GET.get("page"))
    rows = [
        {"page_url": _page_url(page), "title": page.primary_title or f"Page {page.pk}"}
        for page in page_obj
    ]
    return render(
        request,
        "webui/watchlist_pages.html",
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
