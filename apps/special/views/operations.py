"""Read-only operation history API view."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.views import APIView
from django.utils.translation import gettext_lazy as _

from apps.core.exceptions import PermissionDenied
from apps.core.permissions import can
from apps.special.models import OperationLog
from apps.special.services.operations import visible_operation_history


class OperationFilterSerializer(serializers.Serializer):
    """Optional filters for operation history."""

    target_type = serializers.CharField(label=_("Target type"), required=False, max_length=32)
    target_id = serializers.IntegerField(label=_("Target ID"), required=False, min_value=0)
    target_title = serializers.CharField(label=_("Target title"), required=False, max_length=255)
    event = serializers.CharField(label=_("Event"), required=False, max_length=32)
    since = serializers.DateTimeField(label=_("Since"), required=False)
    until = serializers.DateTimeField(label=_("Until"), required=False)

    def validate(self, attrs):
        """Reject a time interval whose start is after its end."""
        since = attrs.get("since")
        until = attrs.get("until")
        if since is not None and until is not None and since > until:
            raise ValidationError({"until": _("Must be at or after since")})
        return attrs


class OperationLogSerializer(serializers.ModelSerializer):
    """Public operation history representation."""

    class Meta:
        model = OperationLog
        fields = [
            "id",
            "event",
            "target_type",
            "target_id",
            "target_title",
            "actor",
            "actor_name",
            "reason",
            "details",
            "created_at",
        ]


class OperationHistoryView(APIView):
    """Return paginated operation history filtered by target and time."""

    serializer_class = OperationLogSerializer

    @extend_schema(
        operation_id="api_operation_history",
        parameters=[OperationFilterSerializer],
        responses=OperationLogSerializer(many=True),
    )
    def get(self, request):
        """Return visible operation history."""
        if not can(request.user, "read"):
            raise PermissionDenied(str(_("You may not read operation history")))
        filters = OperationFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        data = filters.validated_data
        queryset = visible_operation_history(
            request.user,
            target_type=data.get("target_type"),
            target_id=data.get("target_id"),
            event=data.get("event"),
            since=data.get("since"),
            until=data.get("until"),
        )
        if not can(request.user, "block"):
            queryset = queryset.exclude(target_type__in=("ip", "ip_range"))
        if data.get("target_title"):
            queryset = queryset.filter(target_title=data["target_title"])
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(OperationLogSerializer(page, many=True).data)
