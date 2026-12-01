"""Read-only search API."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.search.models import SearchDocument
from apps.search.services.index import search_documents, search_snippet


class SearchQuerySerializer(serializers.Serializer):
    """Query input for the search endpoint."""

    q = serializers.CharField(min_length=1, max_length=255, trim_whitespace=True)


class SearchResultSerializer(serializers.ModelSerializer):
    """A page hit with a plain-text contextual excerpt."""

    page_id = serializers.IntegerField(read_only=True)
    revision_id = serializers.IntegerField(source="source_revision_id", read_only=True)
    snippet = serializers.SerializerMethodField()

    class Meta:
        model = SearchDocument
        fields = ["page_id", "title", "revision_id", "snippet", "updated_at"]

    def get_snippet(self, obj) -> str:
        """Return a plain-text excerpt around the current query."""
        return search_snippet(obj, self.context["query"])


class SearchView(APIView):
    """Search indexed current-page text and properties."""

    serializer_class = SearchResultSerializer

    @extend_schema(
        operation_id="api_search_pages",
        parameters=[SearchQuerySerializer],
        responses=SearchResultSerializer(many=True),
    )
    def get(self, request):
        """Return paginated search results."""
        serializer = SearchQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data["q"]
        queryset = search_documents(query=query, user=request.user)
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        data = SearchResultSerializer(page, many=True, context={"query": query}).data
        return paginator.get_paginated_response(data)
