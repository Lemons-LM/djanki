"""Chronological API view for recent page revisions."""

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import RevisionBriefSerializer
from apps.core.models.revision import Revision
from apps.core.selectors import visible_pages


class RecentChangesView(APIView):
    """List recent revisions for pages visible to the requesting user."""

    serializer_class = RevisionBriefSerializer

    def get(self, request):
        """Return a paginated, newest-first feed without revision slot content."""
        visible_page_ids = visible_pages(request.user).values("pk")
        queryset = (
            Revision.objects.filter(
                page_id__in=visible_page_ids,
                deleted=False,
                suppressed=False,
            )
            .select_related("page", "author")
            .order_by("-created_at", "-pk")
        )
        paginator = PageNumberPagination()
        revisions = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            RevisionBriefSerializer(revisions, many=True).data
        )
