"""Browser-facing page rendering, editing and canonical redirects."""

from django.conf import settings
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
from django.utils.translation import get_language

from apps.core.constants import ContentModel, SlotRole
from apps.core.exceptions import (
    ContentValidationError,
    EditConflict,
    InvalidRevisionSlug,
    InvalidTitle,
    PageNotFound,
    PermissionDenied,
    RedirectLoop,
    RevisionNotFound,
    TitleConflict,
)
from apps.core.namespaces import CATEGORY, FILE, MEDIAWIKI, namespace_name
from apps.core.permissions import can, can_review_suppressed
from apps.core.services.content import copy_properties, default_properties
from apps.core.services.diff import diff_revisions
from apps.core.services.pages import create_page, edit_page
from apps.core.services.parser import render_markdown_text, render_wikitext
from apps.core.services.revisions import get_revision_state, resolve_revision
from apps.core.services.titles import resolve_title
from apps.core.titles import normalize_title
from apps.file.exceptions import FileConflict
from apps.file.services.description import build_file_properties
from apps.file.services.files import image_url_map, upload_file
from apps.property.selectors import category_members
from apps.user.services.watchlist import is_watching, unwatch_page, watch_page
from apps.template.services.transclusion import expand_templates

from apps.interface.services.messages import ui
from apps.webui.forms import EditPageForm, UploadFileForm, split_list
from apps.webui.links import wiki_edit_url
from apps.webui.seo import article_json_ld, plain_text_summary
from common.hooks import apply_filters


def page_view(request, title: str) -> HttpResponse:
    """Render a page, with MediaWiki-style ``?action=`` compatibility dispatch."""
    action = request.GET.get("action")
    if action in (None, "", "view"):
        action = None
    if action == "edit":
        return edit_view(request, title)
    if action == "history":
        from apps.webui.views.navigation import history_view

        return history_view(request, title)
    if action == "watch":
        return watch_view(request, title)
    if action:
        raise Http404
    try:
        resolution = resolve_title(title)
    except PageNotFound as exc:
        file_response = _file_view(request, title)
        if file_response is not None:
            return file_response
        try:
            normalized = normalize_title(title)
        except InvalidTitle:
            raise Http404 from exc
        if normalized.namespace == FILE or not can(request.user, "read"):
            raise Http404 from exc
        if normalized.namespace == CATEGORY:
            from apps.webui.views.navigation import category_view

            return category_view(request, normalized)
        return render(
            request,
            "webui/missing.html",
            {
                "title": normalized.full_title,
                "edit_url": wiki_edit_url(normalized.full_title),
            },
            status=404,
        )
    except (InvalidTitle, RedirectLoop) as exc:
        raise Http404 from exc

    page = resolution.page
    if not can(request.user, "read", page):
        raise Http404

    diff_value = request.GET.get("diff")
    if diff_value:
        return _diff_view(request, page, request.GET.get("oldid"), diff_value)

    oldid = request.GET.get("oldid")
    if oldid:
        try:
            target_revision = resolve_revision(oldid)
        except (InvalidRevisionSlug, RevisionNotFound) as exc:
            raise Http404 from exc
        if target_revision.page_id != page.pk:
            raise Http404
        if target_revision.suppressed and not can_review_suppressed(request.user):
            raise Http404
        return HttpResponseRedirect(reverse("wiki-revision", kwargs={"lookup": oldid}))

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
    canonical_title = _full_title(
        resolution.canonical_binding.namespace,
        resolution.canonical_binding.display_title,
    )
    if page.namespace == FILE:
        return _file_page_response(request, page, revision, state, canonical_title)

    main_slot = state[SlotRole.MAIN]
    main_text = expand_templates(
        main_slot.text,
        user=request.user,
        context_title=canonical_title,
    )
    images = image_url_map(main_text)
    if main_slot.content_model == ContentModel.MARKDOWN:
        content = render_markdown_text(main_text, image_map=images)
    else:
        content = render_wikitext(main_text, image_map=images)
    content = str(
        apply_filters(
            "render.html",
            content,
            page=page,
            content_model=main_slot.content_model,
        )
    )
    watching = is_watching(user=request.user, page=page)
    category_rows = []
    if page.namespace == CATEGORY and page.primary_title:
        normalized_page_title = normalize_title(page.primary_title, CATEGORY)
        category_rows = [
            {
                "page_url": reverse(
                    "wiki-page",
                    kwargs={
                        "title": _full_title(
                            binding.page.namespace,
                            binding.page.primary_title or f"Page {binding.page_id}",
                        )
                    },
                ),
                "title": binding.page.primary_title or f"Page {binding.page_id}",
            }
            for binding in category_members(
                normalized_page_title.key,
                namespace=CATEGORY,
                hide_suppressed_revisions=not can_review_suppressed(request.user),
            )
        ]
    summary = plain_text_summary(content)
    return render(
        request,
        "webui/page.html",
        {
            "title": canonical_title,
            "page": page,
            "revision": revision,
            "content": content,
            "meta_description": summary,
            "meta_structured_data": article_json_ld(
                title=canonical_title,
                url=request.build_absolute_uri(request.path),
                description=summary,
                modified=revision.created_at.isoformat(),
                author=revision.author_name or None,
                language=get_language() or None,
            ),
            "category_rows": category_rows,
            "watching": watching,
            "watch_action": "unwatch" if watching else "watch",
            "watch_label": "Unwatch" if watching else "Watch",
            "can_edit": can(request.user, "edit", page),
            "edit_url": wiki_edit_url(
                _full_title(
                    resolution.canonical_binding.namespace,
                    resolution.canonical_binding.display_title,
                )
            ),
        },
    )


def edit_view(request, title: str) -> HttpResponse:
    """Render an edit form and persist submitted main-slot text through core services."""
    if request.method not in ("GET", "POST"):
        return HttpResponseNotAllowed(["GET", "POST"])

    try:
        resolution = resolve_title(title)
    except PageNotFound:
        return _missing_edit_view(request, title)
    except (InvalidTitle, RedirectLoop) as exc:
        raise Http404 from exc

    page = resolution.page
    canonical_title = _full_title(
        resolution.canonical_binding.namespace,
        resolution.canonical_binding.display_title,
    )
    if request.method == "GET" and (resolution.is_alias or resolution.is_redirect):
        return HttpResponsePermanentRedirect(wiki_edit_url(canonical_title))
    if not can(request.user, "edit", page):
        return HttpResponseForbidden(ui("You do not have permission to edit this page."))

    revision = page.current_revision
    if revision is None:
        raise Http404
    state = get_revision_state(revision)
    is_file_page = page.namespace == FILE
    if request.method == "GET":
        initial = {
            "main": state[SlotRole.MAIN].text,
            "base_revid": revision.pk,
        }
        if is_file_page:
            initial.update(_file_form_initial(state[SlotRole.PROPERTIES].as_json()))
        form = EditPageForm(initial=initial)
        return _render_edit_form(request, canonical_title, form, file_page=is_file_page)

    form = EditPageForm(request.POST)
    if not form.is_valid():
        return _render_edit_form(
            request, canonical_title, form, status=400, file_page=is_file_page
        )

    try:
        if is_file_page:
            properties = _file_properties_from_form(
                state[SlotRole.PROPERTIES].as_json(), form
            )
            edit_page(
                page_id=page.pk,
                author=request.user,
                base_revid=form.cleaned_data["base_revid"],
                main=form.cleaned_data["main"],
                properties=properties,
                comment=form.cleaned_data["comment"],
            )
        else:
            edit_page(
                page_id=page.pk,
                author=request.user,
                base_revid=form.cleaned_data["base_revid"],
                main=form.cleaned_data["main"],
                comment=form.cleaned_data["comment"],
            )
    except EditConflict:
        form.add_error(
            None,
            "This page changed while you were editing. Copy your text, reload, and compare.",
        )
        return _render_edit_form(
            request, canonical_title, form, status=409, file_page=is_file_page
        )
    except (ContentValidationError, InvalidTitle, TitleConflict) as exc:
        form.add_error(None, getattr(exc, "message", str(exc)))
        return _render_edit_form(
            request, canonical_title, form, status=400, file_page=is_file_page
        )
    except PermissionDenied:
        return HttpResponseForbidden(ui("You do not have permission to edit this page."))

    return HttpResponseRedirect(reverse("wiki-page", kwargs={"title": canonical_title}))


def _file_form_initial(properties: dict) -> dict[str, str]:
    """Return edit-form initial values for a file description page."""
    titles = properties.get("titles")
    titles = titles if isinstance(titles, dict) else {}
    aliases = titles.get("aliases")
    aliases = aliases if isinstance(aliases, list) else []
    categories = properties.get("categories")
    categories = categories if isinstance(categories, list) else []
    file_info = properties.get("file")
    file_info = file_info if isinstance(file_info, dict) else {}
    return {
        "aliases": ", ".join(item for item in aliases if isinstance(item, str)),
        "categories": ", ".join(item for item in categories if isinstance(item, str)),
        "description": file_info.get("description", ""),
        "license": file_info.get("license", ""),
        "author": file_info.get("author", ""),
        "source": file_info.get("source", ""),
    }


def _file_properties_from_form(properties: dict, form: EditPageForm) -> dict:
    """Merge the file-page form fields into a copy of the current properties."""
    updated = copy_properties(properties)
    updated["titles"]["aliases"] = split_list(form.cleaned_data["aliases"])
    updated["categories"] = split_list(form.cleaned_data["categories"])
    return build_file_properties(
        updated,
        description=form.cleaned_data["description"],
        license=form.cleaned_data["license"],
        author=form.cleaned_data["author"],
        source=form.cleaned_data["source"],
    )


def _render_edit_form(
    request,
    title: str,
    form: EditPageForm,
    *,
    status: int = 200,
    file_page: bool = False,
) -> HttpResponse:
    """Render the edit form with its canonical title and supplied status."""
    return render(
        request,
        "webui/edit.html",
        {"title": title, "form": form, "file_page": file_page},
        status=status,
    )


def _full_title(namespace: int, display_title: str) -> str:
    """Return a namespace-prefixed display title for browser URLs and headings."""
    prefix = namespace_name(namespace)
    return f"{prefix}:{display_title}" if prefix else display_title


def _file_page_response(
    request,
    page,
    revision,
    state,
    canonical_title: str,
) -> HttpResponse:
    """Render a File-namespace description page with its file facts."""
    from apps.file.models import File

    normalized = normalize_title(canonical_title, FILE)
    file_record = File.objects.filter(
        namespace=FILE,
        title=normalized.display,
        is_deleted=False,
    ).first()

    main_slot = state[SlotRole.MAIN]
    main_text = expand_templates(main_slot.text, user=request.user, context_title=canonical_title)
    images = image_url_map(main_text)
    if main_slot.content_model == ContentModel.MARKDOWN:
        content = render_markdown_text(main_text, image_map=images)
    else:
        content = render_wikitext(main_text, image_map=images)
    content = str(
        apply_filters(
            "render.html",
            content,
            page=page,
            content_model=main_slot.content_model,
        )
    )

    properties = state[SlotRole.PROPERTIES].as_json()
    raw_file_info = properties.get("file")
    file_info = raw_file_info if isinstance(raw_file_info, dict) else {}
    raw_categories = properties.get("categories")
    category_rows = []
    if isinstance(raw_categories, list):
        for raw in raw_categories:
            if not isinstance(raw, str) or not raw.strip():
                continue
            category = normalize_title(raw, CATEGORY)
            category_rows.append(
                {
                    "title": category.display,
                    "url": reverse(
                        "wiki-page",
                        kwargs={"title": _full_title(CATEGORY, category.display)},
                    ),
                }
            )

    watching = is_watching(user=request.user, page=page)
    return render(
        request,
        "webui/file.html",
        {
            "title": canonical_title,
            "file": file_record,
            "has_page": True,
            "download_url": (
                reverse("api-file-download", kwargs={"file_id": file_record.pk})
                if file_record is not None
                else ""
            ),
            "content": content,
            "page": page,
            "revision": revision,
            "can_edit": can(request.user, "edit", page),
            "edit_url": wiki_edit_url(canonical_title),
            "watching": watching,
            "watch_action": "unwatch" if watching else "watch",
            "file_info": file_info,
            "category_rows": category_rows,
        },
    )


def _file_view(request, raw_title: str) -> HttpResponse | None:
    """Render a File-namespace description page, or return ``None`` if it is not one."""
    try:
        normalized = normalize_title(raw_title)
    except InvalidTitle:
        return None
    if normalized.namespace != FILE:
        return None
    if not can(request.user, "read"):
        raise Http404

    from apps.file.models import File

    file_record = File.objects.filter(
        namespace=FILE,
        title=normalized.display,
        is_deleted=False,
    ).first()
    if file_record is None:
        return None
    return render(
        request,
        "webui/file.html",
        {
            "title": normalized.full_title,
            "file": file_record,
            "has_page": False,
            "download_url": reverse("api-file-download", kwargs={"file_id": file_record.pk}),
            "can_create": can(request.user, "edit"),
            "create_url": wiki_edit_url(normalized.full_title),
            "file_info": {},
            "category_rows": [],
            "content": "",
        },
    )


def _diff_view(request, page, oldid: str | None, diff_value: str) -> HttpResponse:
    """Render a unified diff for ``diff=prev`` or an explicit revision range."""
    if not oldid:
        raise Http404
    try:
        base_revision = resolve_revision(oldid)
        if diff_value == "prev":
            old_revision = base_revision.parent_revision
            new_revision = base_revision
        else:
            old_revision = base_revision
            new_revision = resolve_revision(diff_value)
    except (InvalidRevisionSlug, RevisionNotFound) as exc:
        raise Http404 from exc
    if old_revision is None:
        raise Http404

    for revision in (old_revision, new_revision):
        if revision.page_id != page.pk:
            raise Http404
        if revision.suppressed and not can_review_suppressed(request.user):
            raise Http404

    result = diff_revisions(old_revision, new_revision)
    main_slot = result["slots"].get(SlotRole.MAIN, {})
    return render(
        request,
        "webui/diff.html",
        {
            "title": page.primary_title or f"Page {page.pk}",
            "old_revid": old_revision.pk,
            "new_revid": new_revision.pk,
            "unified": main_slot.get("unified", ""),
        },
    )


def watch_view(request, title: str) -> HttpResponse:
    """Toggle the caller's watchlist entry for a page."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    try:
        resolution = resolve_title(title)
    except (InvalidTitle, PageNotFound, RedirectLoop) as exc:
        raise Http404 from exc
    page = resolution.page
    if not can(request.user, "read", page):
        raise Http404
    if not request.user.is_authenticated:
        return HttpResponseForbidden(ui("Sign in to manage your watchlist"))
    if request.POST.get("action") == "unwatch":
        unwatch_page(user=request.user, page=page)
    else:
        watch_page(user=request.user, page=page)
    canonical_title = _full_title(
        resolution.canonical_binding.namespace,
        resolution.canonical_binding.display_title,
    )
    return HttpResponseRedirect(reverse("wiki-page", kwargs={"title": canonical_title}))


def _missing_edit_view(request, title: str) -> HttpResponse:
    """Create a page from the browser when the title does not exist yet."""
    try:
        normalized = normalize_title(title)
    except InvalidTitle as exc:
        raise Http404 from exc
    if not can(request.user, "edit"):
        return HttpResponseForbidden(ui("You do not have permission to create pages."))
    if normalized.namespace == MEDIAWIKI and not can(request.user, "edit_interface"):
        return HttpResponseForbidden(ui("You do not have permission to edit the interface."))

    is_file_page = normalized.namespace == FILE
    if request.method == "GET":
        form = EditPageForm(initial={"main": "", "base_revid": 0})
        return _render_edit_form(
            request, normalized.full_title, form, file_page=is_file_page
        )

    form = EditPageForm(request.POST)
    if not form.is_valid():
        return _render_edit_form(
            request, normalized.full_title, form, status=400, file_page=is_file_page
        )
    try:
        if is_file_page:
            properties = _file_properties_from_form(
                default_properties(normalized.display), form
            )
            create_page(
                title=normalized.display,
                namespace=normalized.namespace,
                main_content=form.cleaned_data["main"],
                author=request.user,
                properties=properties,
                comment=form.cleaned_data["comment"],
                content_model=ContentModel.MARKDOWN,
            )
        else:
            create_page(
                title=normalized.display,
                namespace=normalized.namespace,
                main_content=form.cleaned_data["main"],
                author=request.user,
                comment=form.cleaned_data["comment"],
                content_model=ContentModel.MARKDOWN,
            )
    except (ContentValidationError, InvalidTitle, TitleConflict) as exc:
        form.add_error(None, exc.message if hasattr(exc, "message") else str(exc))
        return _render_edit_form(
            request, normalized.full_title, form, status=400, file_page=is_file_page
        )
    except PermissionDenied:
        return HttpResponseForbidden(ui("You do not have permission to create pages."))
    return HttpResponseRedirect(reverse("wiki-page", kwargs={"title": normalized.full_title}))


def upload_view(request) -> HttpResponse:
    """Render an upload form and store the submitted file."""
    if request.method not in ("GET", "POST"):
        return HttpResponseNotAllowed(["GET", "POST"])
    if not request.user.is_authenticated or not can(request.user, "upload"):
        return HttpResponseForbidden(ui("You do not have permission to upload files."))

    context = {"form": UploadFileForm(), "max_bytes": settings.MAX_FILE_UPLOAD_BYTES}
    if request.method == "GET":
        return render(request, "webui/upload.html", context)

    form = UploadFileForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(
            request,
            "webui/upload.html",
            {"form": form, "max_bytes": settings.MAX_FILE_UPLOAD_BYTES},
            status=400,
        )
    try:
        file_record = upload_file(
            uploaded_file=form.cleaned_data["file"],
            author=request.user,
            title=form.cleaned_data["title"] or None,
            comment=form.cleaned_data["comment"],
            description=form.cleaned_data["description"],
            license=form.cleaned_data["license"],
            author_text=form.cleaned_data["author"],
            source=form.cleaned_data["source"],
            categories=split_list(form.cleaned_data["categories"]),
        ).value
    except (FileConflict, ContentValidationError, InvalidTitle) as exc:
        form.add_error(None, exc.message if hasattr(exc, "message") else str(exc))
        return render(
            request,
            "webui/upload.html",
            {"form": form, "max_bytes": settings.MAX_FILE_UPLOAD_BYTES},
            status=400,
        )
    return HttpResponseRedirect(
        reverse(
            "wiki-page",
            kwargs={"title": _full_title(FILE, file_record.title)},
        )
    )
