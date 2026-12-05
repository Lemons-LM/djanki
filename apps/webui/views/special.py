"""Browser-facing special pages: index, listings and maintenance actions."""

from __future__ import annotations

import random
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.http import (
    Http404,
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseForbidden,
    HttpResponseNotAllowed,
    HttpResponseRedirect,
)
from django.shortcuts import render
from django.urls import reverse

from apps.core.permissions import can
from apps.core.selectors import visible_pages
from apps.special.services.cells import page_url
from apps.special.services.listings import get_listing, listing_sections, resolve_params
from apps.special.services.maintenance import MAINTENANCE_ACTIONS
from apps.special.services.operations import record_operation

PAGE_SIZE = 50
"""Rows per page in the generic listing view."""


def special_index_view(request) -> HttpResponse:
    """Render the index of special pages."""
    if not can(request.user, "read"):
        return HttpResponseForbidden("You may not read this wiki.")
    return render(
        request,
        "webui/special/index.html",
        {
            "sections": listing_sections(),
            "maintenance_url": reverse("wiki-special-maintenance"),
        },
    )


def special_listing_view(request, listing: str) -> HttpResponse:
    """Render one registered listing with pagination and read checks."""
    entry = get_listing(listing)
    if entry is None:
        raise Http404
    if not can(request.user, "read"):
        return HttpResponseForbidden("You may not read this wiki.")

    params = resolve_params(entry, request.GET)
    page_obj = Paginator(entry.source(request, params), PAGE_SIZE).get_page(request.GET.get("page"))
    rows = [entry.row(obj) for obj in page_obj]
    query = urlencode({key: value for key, value in params.items() if value})
    return render(
        request,
        "webui/special/list.html",
        {
            "listing": entry,
            "columns": entry.columns,
            "rows": rows,
            "page_obj": page_obj,
            "page_query": f"&{query}" if query else "",
        },
    )


def special_random_view(request) -> HttpResponse:
    """Redirect to a random visible page."""
    if not can(request.user, "read"):
        return HttpResponseForbidden("You may not read this wiki.")
    queryset = visible_pages(request.user)
    count = queryset.count()
    if count == 0:
        raise Http404
    page = queryset[random.randrange(count)]
    title = page.primary_title
    if not title:
        raise Http404
    return HttpResponseRedirect(page_url(page.namespace, title))


def special_maintenance_view(request) -> HttpResponse:
    """Render the maintenance-actions index."""
    if not can(request.user, "read"):
        return HttpResponseForbidden("You may not read this wiki.")
    return render(
        request,
        "webui/special/action.html",
        {"actions": list(MAINTENANCE_ACTIONS.values())},
    )


def special_action_view(request, action: str) -> HttpResponse:
    """Run one maintenance action, in check or run mode."""
    definition = MAINTENANCE_ACTIONS.get(action)
    if definition is None:
        raise Http404
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    if not can(request.user, "import"):
        return HttpResponseForbidden("You may not run maintenance actions.")

    mode = request.POST.get("mode", "run")
    if mode not in {"check", "run"}:
        return HttpResponseBadRequest("mode must be 'check' or 'run'.")
    check_only = mode == "check"
    if mode == "run" and definition.requires_confirm and request.POST.get("confirm") != "yes":
        return HttpResponseBadRequest("Confirmation is required: pass confirm=yes.")

    report = definition.run(check_only)
    if not check_only:
        record_operation(
            event=definition.event,
            target_type="maintenance",
            target_id=None,
            actor=request.user,
            target_title=definition.label,
            details=report,
        )
    return render(
        request,
        "webui/special/action.html",
        {
            "actions": list(MAINTENANCE_ACTIONS.values()),
            "result": report,
            "result_action": definition,
            "check_only": check_only,
        },
    )
