"""Thin MediaWiki action API compatibility views."""

from django.db.models import Q
from django.urls import reverse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.mediawiki.serializers import MediaWikiActionSerializer
from apps.core.constants import ContentModel
from apps.core.models.revision import Revision
from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import NAMESPACE_NAMES, namespace_name
from apps.core.permissions import can_review_suppressed, can_view_deleted, require
from apps.core.selectors import title_binding_history, visible_pages
from apps.core.titles import normalize_title
from apps.core.services.moves import move_page
from apps.core.exceptions import PageNotFound
from apps.core.services.pages import create_page, delete_page, edit_page, restore_page
from apps.core.services.parser import (
    parse_wikitext,
    render_markdown_text,
    render_wikitext,
)
from apps.core.services.protection import protect_page
from apps.file.services.files import upload_file
from apps.core.services.revisions import get_revision_state
from apps.core.services.titles import resolve_title
from apps.search.services.index import search_documents, search_snippet
from apps.special.models import OperationLog
from apps.special.services.operations import DELETE_EVENTS
from apps.template.services.transclusion import expand_templates
from apps.user.services.watchlist import unwatch_page, watch_page, watchlist_pages

NAMESPACE_IDS_BY_NAME = {
    name.casefold(): namespace_id for namespace_id, name in NAMESPACE_NAMES.items() if name
}

LOG_TYPE_EVENTS = {
    "delete": {"page.deleted", "page.restored"},
    "move": {"page.moved", "file.moved"},
    "protect": {"page.protected"},
    "create": {"page.created"},
    "upload": {"file.uploaded"},
    "block": {"user.blocked", "user.unblocked"},
}
"""MediaWiki log types mapped to the operation-log events they contain."""

LOG_EVENT_MAP = {
    "page.deleted": ("delete", "delete"),
    "page.restored": ("delete", "restore"),
    "page.moved": ("move", "move"),
    "file.moved": ("move", "move"),
    "page.protected": ("protect", "protect"),
    "page.created": ("create", "create"),
    "file.uploaded": ("upload", "upload"),
    "user.blocked": ("block", "block"),
    "user.unblocked": ("block", "unblock"),
}
"""Operation-log events mapped to ``(log type, action)``."""


def _split_title(raw_title: str, default_namespace: int) -> tuple[str, int]:
    """Separate a registered namespace prefix from a MediaWiki-style title."""
    prefix, separator, title = raw_title.partition(":")
    normalized_prefix = prefix.replace("_", " ").casefold()
    if separator and normalized_prefix in NAMESPACE_IDS_BY_NAME:
        return title, NAMESPACE_IDS_BY_NAME[normalized_prefix]
    return raw_title, default_namespace


def _full_title(display_title: str | None, namespace: int) -> str:
    """Return a display title with its registered namespace prefix."""
    if display_title is None:
        raise serializers.ValidationError("The page has no active primary title.")
    prefix = namespace_name(namespace)
    return f"{prefix}:{display_title}" if prefix else display_title


class MediaWikiActionView(APIView):
    """Expose the supported query, parse, edit, move, delete, undelete, protect and upload actions."""

    serializer_class = MediaWikiActionSerializer

    def get(self, request):
        """Handle read-only query actions over GET."""
        return self._dispatch(request, request.query_params, is_get=True)

    def post(self, request):
        """Handle action requests submitted over POST."""
        return self._dispatch(request, request.data, is_get=False)

    def _dispatch(self, request, data, *, is_get: bool) -> Response:
        """Validate an action and route it to the corresponding core service."""
        serializer = MediaWikiActionSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        action = values["action"]
        if is_get and action not in ("query", "parse"):
            raise serializers.ValidationError("Write actions require POST.")
        if action == "query":
            if values.get("list_set"):
                return self._list_query(request, values)
            if values.get("meta_set"):
                return self._meta_query(request, values)
            return self._query(request, values)
        if action == "parse":
            return self._parse(request, values)
        if action == "edit":
            return self._edit(request, values)
        if action == "delete":
            return self._delete(request, values)
        if action == "undelete":
            return self._undelete(request, values)
        if action == "protect":
            return self._protect(request, values)
        if action == "upload":
            return self._upload(request, values)
        if action == "watch":
            return self._watch(request, values)
        return self._move(request, values)

    def _query(self, request, values: dict) -> Response:
        """Return page metadata and, when requested, revision history."""
        title, namespace = _split_title(values["title"], values["namespace"])
        props = values.get("prop_set", set())
        file_namespace = NAMESPACE_IDS_BY_NAME.get("file", 6)
        if namespace == file_namespace and ("imageinfo" in props or "fileusage" in props):
            return self._file_query(request, title, file_namespace, props)
        resolution = resolve_title(title, namespace)
        page = resolution.page
        require(request.user, "read", page)
        revision = page.current_revision
        if revision is None:
            raise serializers.ValidationError("The page has no current revision.")
        slots = get_revision_state(revision)
        main_content = slots["main"]
        page_payload: dict = {
            "pageid": page.pk,
            "ns": page.namespace,
            "title": _full_title(page.primary_title, page.namespace),
            "lastrevid": revision.pk,
            "length": main_content.size,
        }
        props = values.get("prop_set", set())
        if "revisions" in props:
            page_payload["revisions"] = self._revisions(request, page, values)
        if "categories" in props:
            page_payload["categories"] = self._category_rows(slots["properties"].as_json())
        if "links" in props:
            page_payload["links"] = self._link_rows(main_content.text)
        if "images" in props:
            page_payload["images"] = self._image_rows(main_content.text)
        if "info" in props:
            inprops = values.get("inprop_set", set())
            if "url" in inprops:
                full_title = _full_title(page.primary_title, page.namespace)
                page_payload["fullurl"] = reverse("wiki-page", kwargs={"title": full_title})
                page_payload["editurl"] = (
                    f"{reverse('wiki-page', kwargs={'title': full_title})}?action=edit"
                )
            if "protection" in inprops:
                page_payload["protection"] = self._protection_rows(page)
        return Response({"query": {"pages": {str(page.pk): page_payload}}})

    def _protection_rows(self, page) -> list[dict]:
        """Return active protection rows in the MediaWiki info shape."""
        return [
            {
                "type": protection.action,
                "level": protection.level,
                "expiry": (
                    protection.expires_at.isoformat()
                    if protection.expires_at is not None
                    else "infinite"
                ),
            }
            for protection in page.protections.order_by("action")
            if protection.is_active
        ]

    def _file_query(self, request, title: str, file_namespace: int, props: set[str]) -> Response:
        """Return imageinfo and/or fileusage for a File-namespace title."""
        from apps.file.models import File

        require(request.user, "read")
        normalized = normalize_title(title, file_namespace)
        full_title = _full_title(normalized.display, file_namespace)
        file_record = File.objects.filter(
            namespace=file_namespace,
            title=normalized.display,
            is_deleted=False,
        ).first()
        payload: dict = {"ns": file_namespace, "title": full_title}
        if "imageinfo" in props:
            if file_record is None:
                payload["missing"] = ""
            else:
                payload["imagerepository"] = "local"
                payload["imageinfo"] = [
                    {
                        "url": reverse(
                            "api-file-download",
                            kwargs={"file_id": file_record.pk},
                        ),
                        "size": file_record.size,
                        "sha1": file_record.sha1,
                        "mime": file_record.mime_type,
                        "timestamp": file_record.created_at.isoformat(),
                        "user": (
                            file_record.uploaded_by.username if file_record.uploaded_by else ""
                        ),
                    }
                ]
        if "fileusage" in props:
            payload["fileusage"] = self._file_usage_rows(request, normalized.key)
        key = str(file_record.pk) if file_record is not None else "-1"
        return Response({"query": {"pages": {key: payload}}})

    def _file_usage_rows(self, request, normalized_title: str) -> list[dict]:
        """Return visible pages whose current revision uses the file."""
        from apps.file.models import FileUsageBinding

        file_namespace = NAMESPACE_IDS_BY_NAME.get("file", 6)
        queryset = FileUsageBinding.objects.filter(
            namespace=file_namespace,
            normalized_title=normalized_title,
            released_at__isnull=True,
        ).select_related("page")
        if not can_view_deleted(request.user):
            queryset = queryset.filter(page__is_deleted=False, page__is_suppressed=False)
        if not can_review_suppressed(request.user):
            queryset = queryset.filter(
                Q(page__current_revision__isnull=True) | Q(page__current_revision__suppressed=False)
            )
        rows: list[dict] = []
        for binding in queryset.order_by("page_id"):
            page = binding.page
            rows.append(
                {
                    "pageid": page.pk,
                    "ns": page.namespace,
                    "title": (
                        _full_title(page.primary_title, page.namespace)
                        if page.primary_title
                        else f"Page {page.pk}"
                    ),
                }
            )
        return rows

    def _watch(self, request, values: dict) -> Response:
        """Add or remove a page from the caller's watchlist."""
        if not request.user.is_authenticated:
            raise serializers.ValidationError("Sign in to manage your watchlist.")
        title, namespace = _split_title(values["title"], values["namespace"])
        resolution = resolve_title(title, namespace)
        page = resolution.page
        require(request.user, "read", page)
        if values["unwatch"]:
            unwatch_page(user=request.user, page=page)
            watched = False
        else:
            watch_page(user=request.user, page=page)
            watched = True
        return Response(
            {
                "watch": {
                    "title": _full_title(page.primary_title, page.namespace),
                    "watched": watched,
                }
            }
        )

    def _all_users(self, limit: int, start: str, token: str) -> tuple[list[dict], str | None]:
        """Return active users ordered by username."""
        from apps.user.models import WikiUser

        queryset = WikiUser.objects.filter(is_active=True, is_deleted=False)
        if start:
            queryset = queryset.filter(username__gte=start)
        if token:
            queryset = queryset.filter(username__gt=token)
        users = list(queryset.order_by("username")[: limit + 1])
        has_more = len(users) > limit
        rows = [{"userid": user.pk, "name": user.username} for user in users[:limit]]
        next_token = users[limit - 1].username if has_more and limit else None
        return rows, next_token

    def _all_categories(
        self, request, limit: int, start: str, token: str
    ) -> tuple[list[dict[str, object]], str | None]:
        """Return visible active category titles, ordered by normalized title."""
        from apps.core.namespaces import CATEGORY
        from apps.property.models import CategoryBinding

        queryset = CategoryBinding.objects.filter(
            released_at__isnull=True,
            namespace=CATEGORY,
            page__is_deleted=False,
        )
        if not can_view_deleted(request.user):
            queryset = queryset.filter(page__is_suppressed=False)
        if not can_review_suppressed(request.user):
            queryset = queryset.filter(
                Q(page__current_revision__isnull=True) | Q(page__current_revision__suppressed=False)
            )
        if start:
            queryset = queryset.filter(normalized_title__gte=start)
        if token:
            queryset = queryset.filter(normalized_title__gt=token)
        bindings = list(
            queryset.values("normalized_title", "display_title")
            .distinct()
            .order_by("normalized_title")[: limit + 1]
        )
        has_more = len(bindings) > limit
        rows: list[dict[str, object]] = [
            {"*": binding["display_title"]} for binding in bindings[:limit]
        ]
        next_value = bindings[limit - 1]["normalized_title"] if has_more and limit else None
        next_token = next_value if isinstance(next_value, str) else None
        return rows, next_token

    def _watchlist(self, request, limit: int) -> list[dict]:
        """Return the caller's watched pages in the MediaWiki shape."""
        if not request.user.is_authenticated:
            raise serializers.ValidationError("Sign in to view your watchlist.")
        rows = []
        for page in watchlist_pages(request.user)[:limit]:
            rows.append(
                {
                    "pageid": page.pk,
                    "ns": page.namespace,
                    "title": (
                        _full_title(page.primary_title, page.namespace)
                        if page.primary_title
                        else f"Page {page.pk}"
                    ),
                    "revid": page.current_revision_id,
                }
            )
        return rows

    def _image_rows(self, text: str) -> list[dict]:
        """Return unique file links as File-namespace titles."""
        file_namespace = NAMESPACE_IDS_BY_NAME.get("file", 6)
        rows: list[dict] = []
        seen: set[str] = set()
        for target in parse_wikitext(text).images:
            title = _full_title(target, file_namespace)
            if title in seen:
                continue
            seen.add(title)
            rows.append({"ns": file_namespace, "title": title})
        return rows

    def _category_rows(self, properties: object) -> list[dict]:
        """Return the page's property categories as MediaWiki category links."""
        if not isinstance(properties, dict):
            return []
        raw_categories = properties.get("categories")
        if not isinstance(raw_categories, list):
            return []
        default_namespace = NAMESPACE_IDS_BY_NAME.get("category", 14)
        rows: list[dict] = []
        for raw in raw_categories:
            if not isinstance(raw, str) or not raw.strip():
                continue
            target, namespace = _split_title(raw.strip(), default_namespace)
            rows.append({"ns": namespace, "title": _full_title(target, namespace)})
        return rows

    def _link_rows(self, text: str) -> list[dict]:
        """Return unique internal link targets with fragments removed."""
        rows: list[dict] = []
        seen: set[tuple[int, str]] = set()
        for raw in parse_wikitext(text).link_targets:
            target, namespace = _split_title(raw.split("#", 1)[0].strip(), 0)
            if not target:
                continue
            title = _full_title(target, namespace)
            key = (namespace, title)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"ns": namespace, "title": title})
        return rows

    def _parse(self, request, values: dict) -> Response:
        """Render a page's current revision to HTML through the parser boundary."""
        raw_title = values.get("page") or values["title"]
        title, namespace = _split_title(raw_title, values["namespace"])
        resolution = resolve_title(title, namespace)
        page = resolution.page
        require(request.user, "read", page)
        revision = page.current_revision
        if revision is None:
            raise serializers.ValidationError("The page has no current revision.")
        main_slot = get_revision_state(revision)["main"]
        full_title = _full_title(page.primary_title, page.namespace)
        expanded = expand_templates(
            main_slot.text,
            user=request.user,
            context_title=full_title,
        )
        html = (
            render_markdown_text(expanded)
            if main_slot.content_model == ContentModel.MARKDOWN
            else render_wikitext(expanded)
        )
        return Response(
            {
                "parse": {
                    "title": _full_title(page.primary_title, page.namespace),
                    "pageid": page.pk,
                    "revid": revision.pk,
                    "text": {"*": html},
                }
            }
        )

    def _meta_query(self, request, values: dict) -> Response:
        """Return siteinfo and/or userinfo metadata."""
        metas = values["meta_set"]
        payload: dict = {}
        if "siteinfo" in metas:
            require(request.user, "read")
            from django.conf import settings as django_settings

            from apps.core.models.page import Page
            from apps.core.models.site import SiteConfig
            from apps.core.namespaces import FIRST_LETTER_CASE_NAMESPACES
            from apps.file.models import File

            config = SiteConfig.get_solo()
            payload["general"] = {
                "sitename": config.site_name,
                "generator": "Djanki",
                "lang": django_settings.LANGUAGE_CODE,
                "case": "first-letter",
            }
            payload["namespaces"] = {
                str(namespace_id): {
                    "id": namespace_id,
                    "case": (
                        "first-letter"
                        if namespace_id in FIRST_LETTER_CASE_NAMESPACES
                        else "case-sensitive"
                    ),
                    "*": name,
                }
                for namespace_id, name in NAMESPACE_NAMES.items()
            }
            countable_pages = Page.objects.filter(is_deleted=False)
            if not can_review_suppressed(request.user):
                countable_pages = countable_pages.filter(is_suppressed=False).filter(
                    Q(current_revision__isnull=True) | Q(current_revision__suppressed=False)
                )
            payload["statistics"] = {
                "pages": countable_pages.count(),
                "files": File.objects.filter(is_deleted=False).count(),
            }
        if "userinfo" in metas:
            user = request.user
            if user.is_authenticated:
                payload["userinfo"] = {
                    "id": user.pk,
                    "name": user.username,
                    "groups": list(user.groups.values_list("name", flat=True)),
                }
            else:
                payload["userinfo"] = {"id": 0, "name": "", "anon": ""}
        return Response({"query": payload})

    def _list_query(self, request, values: dict) -> Response:
        """Return the requested ``list`` modules and continuation tokens."""
        require(request.user, "read")
        modules = values["list_set"]
        payload: dict = {}
        continuation: dict[str, object] = {}
        if "allpages" in modules:
            rows, token = self._allpages(request, values["aplimit"], values["apcontinue"])
            payload["allpages"] = rows
            if token:
                continuation["apcontinue"] = token
        if "search" in modules:
            rows, next_offset = self._search_list(
                request, values["srsearch"], values["srlimit"], values["srcontinue"]
            )
            payload["search"] = rows
            if next_offset is not None:
                continuation["srcontinue"] = next_offset
        if "recentchanges" in modules:
            rows, next_offset = self._recent_changes(
                request, values["rclimit"], values["rccontinue"]
            )
            payload["recentchanges"] = rows
            if next_offset is not None:
                continuation["rccontinue"] = next_offset
        if "prefixsearch" in modules:
            rows, token = self._prefix_search(
                request,
                values["pssearch"],
                values["namespace"],
                values["pslimit"],
                values["pscontinue"],
            )
            payload["prefixsearch"] = rows
            if token:
                continuation["pscontinue"] = token
        if "logevents" in modules:
            rows, next_offset = self._log_events(
                request, values["letype"], values["lelimit"], values["lecontinue"]
            )
            payload["logevents"] = rows
            if next_offset is not None:
                continuation["lecontinue"] = next_offset
        if "allusers" in modules:
            rows, token = self._all_users(values["aulimit"], values["aufrom"], values["aucontinue"])
            payload["allusers"] = rows
            if token:
                continuation["aucontinue"] = token
        if "allcategories" in modules:
            rows, token = self._all_categories(
                request,
                values["aclimit"],
                values["acfrom"],
                values["accontinue"],
            )
            payload["allcategories"] = rows
            if token:
                continuation["accontinue"] = token
        if "watchlist" in modules:
            payload["watchlist"] = self._watchlist(request, values["wllimit"])
        if "allimages" in modules:
            rows, token = self._all_images(
                values["ailimit"], values["aifrom"], values["aicontinue"]
            )
            payload["allimages"] = rows
            if token:
                continuation["aicontinue"] = token
        response: dict = {"query": payload}
        if continuation:
            continuation["continue"] = "||"
            response["continue"] = continuation
        return Response(response)

    def _all_images(self, limit: int, start: str, token: str) -> tuple[list[dict], str | None]:
        """Return active file records ordered by title."""
        from apps.file.models import File

        queryset = File.objects.filter(is_deleted=False)
        if start:
            queryset = queryset.filter(title__gte=start)
        if token:
            queryset = queryset.filter(title__gt=token)
        files = list(queryset.order_by("title")[: limit + 1])
        has_more = len(files) > limit
        rows = [
            {
                "name": file_record.title,
                "title": f"File:{file_record.title}",
                "url": reverse("api-file-download", kwargs={"file_id": file_record.pk}),
                "size": file_record.size,
                "sha1": file_record.sha1,
                "mime": file_record.mime_type,
                "timestamp": file_record.created_at.isoformat(),
                "user": file_record.uploaded_by.username if file_record.uploaded_by else "",
            }
            for file_record in files[:limit]
        ]
        next_token = files[limit - 1].title if has_more and limit else None
        return rows, next_token

    def _log_events(
        self, request, log_type: str, limit: int, offset: int
    ) -> tuple[list[dict], int | None]:
        """Return operation-log entries in the MediaWiki logevents shape."""
        queryset = OperationLog.objects.select_related("actor").exclude(event="page.edited")
        if log_type:
            events = LOG_TYPE_EVENTS.get(log_type)
            if events is None:
                raise serializers.ValidationError({"letype": "Unsupported log type."})
            queryset = queryset.filter(event__in=events)
        if not can_view_deleted(request.user):
            queryset = queryset.exclude(event__in=DELETE_EVENTS)
        logs = list(queryset.order_by("-created_at", "-pk")[offset : offset + limit + 1])
        has_more = len(logs) > limit
        rows: list[dict] = []
        for log in logs[:limit]:
            mapped = LOG_EVENT_MAP[log.event]
            rows.append(
                {
                    "logid": log.pk,
                    "ns": 0,
                    "title": log.target_title or log.actor_name,
                    "type": mapped[0],
                    "action": mapped[1],
                    "user": log.actor_name,
                    "timestamp": log.created_at.isoformat(),
                    "comment": log.reason,
                    "params": log.details,
                }
            )
        return rows, offset + limit if has_more else None

    def _prefix_search(
        self, request, search: str, namespace: int, limit: int, token: str
    ) -> tuple[list[dict], str | None]:
        """Return active primary titles whose normalized title starts with ``search``."""
        from apps.core.exceptions import InvalidTitle
        from apps.core.titles import normalize_title

        target, resolved_namespace = _split_title(search, namespace)
        try:
            key = normalize_title(target, resolved_namespace).key
        except InvalidTitle:
            return [], None
        bindings = TitleBinding.objects.filter(
            is_primary=True,
            released_at__isnull=True,
            namespace=resolved_namespace,
            normalized_title__startswith=key,
            page__is_deleted=False,
        ).select_related("page")
        if token:
            bindings = bindings.filter(normalized_title__gt=token)
        if not can_view_deleted(request.user):
            bindings = bindings.filter(page__is_suppressed=False)
        if not can_review_suppressed(request.user):
            bindings = bindings.filter(page__current_revision__suppressed=False)
        found = list(bindings.order_by("normalized_title")[: limit + 1])
        has_more = len(found) > limit
        rows = [
            {
                "ns": binding.namespace,
                "title": _full_title(binding.display_title, binding.namespace),
                "pageid": binding.page_id,
            }
            for binding in found[:limit]
        ]
        next_token = found[limit - 1].normalized_title if has_more and limit else None
        return rows, next_token

    def _recent_changes(self, request, limit: int, offset: int) -> tuple[list[dict], int | None]:
        """Return newest visible revisions in the MediaWiki recentchanges shape."""
        revisions = Revision.objects.filter(
            page_id__in=visible_pages(request.user).values("pk"),
            deleted=False,
        ).select_related("page", "author")
        if not can_review_suppressed(request.user):
            revisions = revisions.exclude(suppressed=True)
        found = list(revisions.order_by("-created_at", "-pk")[offset : offset + limit + 1])
        has_more = len(found) > limit
        rows: list[dict] = []
        for revision in found[:limit]:
            page = revision.page
            rows.append(
                {
                    "type": "edit",
                    "ns": page.namespace,
                    "title": (
                        _full_title(page.primary_title, page.namespace)
                        if page.primary_title
                        else f"Page {page.pk}"
                    ),
                    "pageid": page.pk,
                    "revid": revision.pk,
                    "old_revid": revision.parent_revision_id,
                    "user": revision.author_name,
                    "timestamp": revision.created_at.isoformat(),
                    "comment": revision.comment,
                    "minor": revision.minor,
                    "bot": revision.bot,
                }
            )
        return rows, offset + limit if has_more else None

    def _allpages(self, request, limit: int, token: str) -> tuple[list[dict], str | None]:
        """Return active primary titles ordered by namespace and title."""
        bindings = TitleBinding.objects.filter(
            is_primary=True,
            released_at__isnull=True,
            page__is_deleted=False,
        ).select_related("page")
        if token:
            namespace_text, separator, title = token.partition("|")
            if separator and namespace_text.isdigit():
                namespace_id = int(namespace_text)
                bindings = bindings.filter(
                    Q(namespace__gt=namespace_id)
                    | Q(namespace=namespace_id, normalized_title__gt=title)
                )
            else:
                bindings = bindings.filter(normalized_title__gt=token)
        if not can_view_deleted(request.user):
            bindings = bindings.filter(page__is_suppressed=False)
        if not can_review_suppressed(request.user):
            bindings = bindings.filter(page__current_revision__suppressed=False)
        found = list(bindings.order_by("namespace", "normalized_title")[: limit + 1])
        has_more = len(found) > limit
        rows = [
            {
                "pageid": binding.page_id,
                "ns": binding.namespace,
                "title": _full_title(binding.display_title, binding.namespace),
            }
            for binding in found[:limit]
        ]
        next_token = (
            f"{found[limit - 1].namespace}|{found[limit - 1].normalized_title}"
            if has_more and limit
            else None
        )
        return rows, next_token

    def _search_list(
        self, request, query: str, limit: int, offset: int
    ) -> tuple[list[dict], int | None]:
        """Return search hits in the MediaWiki ``list=search`` shape."""
        documents = list(
            search_documents(query=query, user=request.user)[offset : offset + limit + 1]
        )
        has_more = len(documents) > limit
        rows = [
            {
                "pageid": document.page_id,
                "ns": document.page.namespace,
                "title": document.title,
                "snippet": search_snippet(document, query),
            }
            for document in documents[:limit]
        ]
        return rows, offset + limit if has_more else None

    def _revisions(self, request, page, values: dict) -> list[dict]:
        """Return the requested revision properties, newest first."""
        rvprops = values.get("rvprop_set", set())
        revisions = page.revisions.filter(deleted=False).select_related("author")
        if not can_review_suppressed(request.user):
            revisions = revisions.exclude(suppressed=True)
        revisions = revisions.prefetch_related("slots__content").order_by("-page_rev_number")[
            : values["rvlimit"]
        ]
        rows: list[dict] = []
        for revision in revisions:
            main = next((slot for slot in revision.slots.all() if slot.role == "main"), None)
            row: dict = {}
            if "ids" in rvprops:
                row["revid"] = revision.pk
                row["parentid"] = revision.parent_revision_id
            if "timestamp" in rvprops:
                row["timestamp"] = revision.created_at.isoformat()
            if "user" in rvprops:
                row["user"] = revision.author_name
            if "comment" in rvprops:
                row["comment"] = revision.comment
            if "size" in rvprops:
                row["size"] = main.content.size if main is not None else 0
            if "flags" in rvprops:
                if revision.minor:
                    row["minor"] = ""
                if revision.bot:
                    row["bot"] = ""
            if "content" in rvprops:
                row["*"] = main.content.data if main is not None else ""
            rows.append(row)
        return rows

    def _edit(self, request, values: dict) -> Response:
        """Create or edit a wikitext page using the core services."""
        title, namespace = _split_title(values["title"], values["namespace"])
        try:
            resolution = resolve_title(title, namespace)
        except PageNotFound:
            if values.get("baserevid") is not None:
                raise serializers.ValidationError(
                    "baserevid must be omitted when creating a page."
                ) from None
            page = create_page(
                title=title,
                namespace=namespace,
                main_content=values["text"],
                author=request.user,
                content_model=ContentModel.WIKITEXT,
                comment=values["comment"],
            ).value
            revision = page.current_revision
            if revision is None:
                raise serializers.ValidationError("The page has no current revision.")
            return Response(
                {
                    "edit": {
                        "result": "Success",
                        "pageid": page.pk,
                        "title": _full_title(page.primary_title, page.namespace),
                        "oldrevid": None,
                        "newrevid": revision.pk,
                    }
                }
            )

        page = resolution.binding.page
        current = page.current_revision
        if current is not None:
            current_main = get_revision_state(current)["main"]
            if current_main.content_model != ContentModel.WIKITEXT:
                raise serializers.ValidationError(
                    "MediaWiki edit is only supported for wikitext pages."
                )
        if values.get("baserevid") is None:
            raise serializers.ValidationError(
                {"baserevid": "This field is required when editing an existing page."}
            )
        revision = edit_page(
            page_id=page.pk,
            author=request.user,
            base_revid=values["baserevid"],
            main=values["text"],
            comment=values["comment"],
            minor=values["minor"],
            bot=values["bot"],
        ).value
        return Response(
            {
                "edit": {
                    "result": "Success",
                    "pageid": revision.page_id,
                    "title": _full_title(
                        revision.page.primary_title,
                        revision.page.namespace,
                    ),
                    "oldrevid": revision.parent_revision_id,
                    "newrevid": revision.pk,
                }
            }
        )

    def _delete(self, request, values: dict) -> Response:
        """Soft-delete a page through the core service."""
        title, namespace = _split_title(values["title"], values["namespace"])
        resolution = resolve_title(title, namespace)
        page = resolution.page
        display_title = _full_title(page.primary_title, page.namespace)
        base_revid = values.get("baserevid") or page.current_revision_id
        if base_revid is None:
            raise serializers.ValidationError("The page has no current revision.")
        delete_page(
            page_id=page.pk,
            author=request.user,
            base_revid=base_revid,
            reason=values["reason"],
        )
        return Response({"delete": {"title": display_title, "reason": values["reason"]}})

    def _undelete(self, request, values: dict) -> Response:
        """Restore a soft-deleted page through the core service."""
        title, namespace = _split_title(values["title"], values["namespace"])
        normalized = normalize_title(title, namespace)
        binding = title_binding_history(
            normalized.key,
            namespace=normalized.namespace,
            hide_suppressed_revisions=False,
        ).first()
        if binding is None:
            raise PageNotFound(details={"title": values["title"]})
        page = binding.page
        display_title = _full_title(binding.display_title, binding.namespace)
        base_revid = values.get("baserevid") or page.current_revision_id
        if base_revid is None:
            raise serializers.ValidationError("The page has no current revision.")
        restore_page(
            page_id=page.pk,
            author=request.user,
            base_revid=base_revid,
            reason=values["reason"],
        )
        return Response({"undelete": {"title": display_title, "reason": values["reason"]}})

    def _protect(self, request, values: dict) -> Response:
        """Update structured page protection through the core service."""
        title, namespace = _split_title(values["title"], values["namespace"])
        resolution = resolve_title(title, namespace)
        page = resolution.page
        display_title = _full_title(page.primary_title, page.namespace)
        base_revid = values.get("baserevid") or page.current_revision_id
        if base_revid is None:
            raise serializers.ValidationError("The page has no current revision.")
        protect_page(
            page_id=page.pk,
            author=request.user,
            protection=values["protection_set"],
            base_revid=base_revid,
            reason=values["reason"],
            expires_at=values["expiry_at"],
        )
        return Response(
            {
                "protect": {
                    "title": display_title,
                    "protections": [
                        {action: level} for action, level in values["protection_set"].items()
                    ],
                    "expiry": values["expiry"] or "infinite",
                }
            }
        )

    def _upload(self, request, values: dict) -> Response:
        """Store a multipart file through the file service."""
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise serializers.ValidationError({"file": "This field is required."})
        file_record = upload_file(
            uploaded_file=uploaded,
            author=request.user,
            title=values.get("filename"),
            comment=values["comment"],
        ).value
        return Response(
            {
                "upload": {
                    "result": "Success",
                    "filename": file_record.title,
                    "size": file_record.size,
                }
            }
        )

    def _move(self, request, values: dict) -> Response:
        """Move a page using the core move service."""
        source_title, namespace = _split_title(values["from_title"], values["namespace"])
        destination_title, destination_namespace = _split_title(values["to_title"], namespace)
        if destination_namespace != namespace:
            raise serializers.ValidationError("Namespace moves are not supported.")
        resolution = resolve_title(source_title, namespace)
        result = move_page(
            page_id=resolution.binding.page_id,
            new_title=destination_title,
            author=request.user,
            base_revid=values["baserevid"],
            reason=values["comment"],
            create_redirect=not values["noredirect"],
        ).value
        return Response(
            {
                "move": {
                    "from": _full_title(result.old_primary, namespace),
                    "to": _full_title(result.new_primary, namespace),
                    "redirectcreated": result.redirect_page is not None,
                    "pageid": result.page.pk,
                    "newrevid": result.revision.pk,
                }
            }
        )
