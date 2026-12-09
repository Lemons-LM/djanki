"""Category membership API views."""

from django.db.models import Count, Max, OuterRef, Subquery

from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.views import APIView

from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import CATEGORY
from apps.core.permissions import can_review_suppressed, can_view_deleted, require
from apps.core.selectors import visible_pages
from apps.core.titles import normalize_title
from apps.property.models import CategoryBinding
from apps.property.selectors import category_binding_history, category_members


class CategoryMemberSerializer(serializers.Serializer):
    """One active page membership in a category."""

    page_id = serializers.IntegerField(source="page.pk")
    page_title = serializers.CharField(source="page.primary_title")
    title = serializers.CharField(source="display_title")
    normalized_title = serializers.CharField()
    sort_key = serializers.CharField()
    bound_at = serializers.DateTimeField(source="created_at")
    created_revision = serializers.IntegerField(source="created_revision_id")


class CategoryBindingHistorySerializer(serializers.Serializer):
    """One membership interval row, active or released."""

    page_id = serializers.IntegerField(source="page.pk")
    page_title = serializers.CharField(source="page.primary_title")
    title = serializers.CharField(source="display_title")
    sort_key = serializers.CharField()
    is_active = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    released_at = serializers.DateTimeField(allow_null=True)


class CategorySummarySerializer(serializers.Serializer):
    """One active category with its current member count."""

    page_id = serializers.IntegerField(source="category_page_id", allow_null=True)
    title = serializers.CharField(source="display_title")
    normalized_title = serializers.CharField()
    members = serializers.IntegerField()


class CategoryListView(APIView):
    """List categories that have active members, with member counts."""

    serializer_class = CategorySummarySerializer

    def get(self, request):
        """Return a paginated, visibility-filtered category index."""
        require(request.user, "read")
        visible_ids = visible_pages(request.user).order_by().values("pk")
        category_page_id = TitleBinding.objects.filter(
            namespace=CATEGORY,
            normalized_title=OuterRef("normalized_title"),
            is_primary=True,
            released_at__isnull=True,
            page__is_deleted=False,
        ).values("page_id")[:1]
        queryset = (
            CategoryBinding.objects.filter(
                namespace=CATEGORY,
                released_at__isnull=True,
                page_id__in=visible_ids,
            )
            .values("normalized_title")
            .annotate(
                display_title=Max("display_title"),
                members=Count("id"),
                category_page_id=Subquery(category_page_id),
            )
            .order_by("normalized_title")
        )
        paginator = PageNumberPagination()
        categories = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            CategorySummarySerializer(categories, many=True).data
        )


class CategoryMembersView(APIView):
    """List the pages that currently belong to a category."""

    serializer_class = CategoryMemberSerializer

    def get(self, request):
        """Return paginated active members of a category."""
        require(request.user, "read")
        title = request.query_params.get("title")
        if not title:
            raise serializers.ValidationError({"title": "This query parameter is required"})
        try:
            namespace = int(request.query_params.get("namespace", CATEGORY))
        except (TypeError, ValueError) as exc:
            raise serializers.ValidationError({"namespace": "This must be an integer"}) from exc

        normalized = normalize_title(title, namespace)
        queryset = category_members(
            normalized.key,
            namespace=normalized.namespace,
            hide_suppressed_revisions=not can_review_suppressed(request.user),
        )
        paginator = PageNumberPagination()
        members = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(CategoryMemberSerializer(members, many=True).data)


class CategoryBindingsView(APIView):
    """Return active and historical membership rows for a category."""

    serializer_class = CategoryBindingHistorySerializer

    def get(self, request):
        """Return paginated membership intervals for a category."""
        require(request.user, "read")
        title = request.query_params.get("title")
        if not title:
            raise serializers.ValidationError({"title": "This query parameter is required"})
        try:
            namespace = int(request.query_params.get("namespace", CATEGORY))
        except (TypeError, ValueError) as exc:
            raise serializers.ValidationError({"namespace": "This must be an integer"}) from exc

        normalized = normalize_title(title, namespace)
        queryset = category_binding_history(
            normalized.key,
            namespace=normalized.namespace,
            hide_suppressed_revisions=not can_review_suppressed(request.user),
        )
        # History must not become a side channel for suppressed or deleted titles.
        if not can_review_suppressed(request.user):
            queryset = queryset.filter(page__is_suppressed=False)
        if not can_view_deleted(request.user):
            queryset = queryset.filter(page__is_deleted=False)
        paginator = PageNumberPagination()
        bindings = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            CategoryBindingHistorySerializer(bindings, many=True).data
        )
