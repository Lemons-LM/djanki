"""Browser-facing page rendering and canonical redirects."""

from django.http import Http404, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.urls import reverse

from apps.core.constants import SlotRole
from apps.core.exceptions import InvalidTitle, PageNotFound, RedirectLoop
from apps.core.namespaces import namespace_name
from apps.core.permissions import can
from apps.core.services.revisions import get_revision_state
from apps.core.services.titles import resolve_title


def page_view(request, title: str) -> HttpResponse:
    """Render a page as escaped text or permanently redirect to its canonical title."""
    try:
        resolution = resolve_title(title)
    except (InvalidTitle, PageNotFound, RedirectLoop) as exc:
        raise Http404 from exc

    page = resolution.page
    if not can(request.user, "read", page):
        raise Http404

    if resolution.is_alias or resolution.is_redirect:
        canonical_path = reverse(
            "wiki-page",
            kwargs={
                "title": _full_title(
                    resolution.canonical_binding.namespace,
                    resolution.canonical_binding.display_title,
                )
            },
        )
        return HttpResponsePermanentRedirect(canonical_path)

    revision = page.current_revision
    if revision is None:
        raise Http404
    state = get_revision_state(revision)
    return render(
        request,
        "webui/page.html",
        {
            "title": _full_title(
                resolution.canonical_binding.namespace,
                resolution.canonical_binding.display_title,
            ),
            "content": state[SlotRole.MAIN].text,
        },
    )


def _full_title(namespace: int, display_title: str) -> str:
    """Return a namespace-prefixed display title for browser URLs and headings."""
    prefix = namespace_name(namespace)
    return f"{prefix}:{display_title}" if prefix else display_title
