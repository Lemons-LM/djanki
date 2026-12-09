"""REST endpoints for managing the caller's API tokens."""

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.user.models import ApiToken
from apps.user.services.tokens import create_api_token, revoke_api_token, rotate_api_token


class ApiTokenSerializer(serializers.ModelSerializer):
    """Token metadata; the key is never listed."""

    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = ApiToken
        fields = [
            "id",
            "label",
            "created_at",
            "expires_at",
            "last_used_at",
            "revoked_at",
            "is_active",
        ]


class IssuedApiTokenSerializer(ApiTokenSerializer):
    """Token metadata plus the plaintext key, returned exactly once."""

    class Meta(ApiTokenSerializer.Meta):
        fields = ApiTokenSerializer.Meta.fields + ["key"]
        extra_kwargs = {"key": {"read_only": True}}


class CreateApiTokenSerializer(serializers.Serializer):
    """Request body for issuing a token."""

    # DRF's ``Field.label`` shadows this declarative field in the stubs.
    label = serializers.CharField(max_length=80)  # type: ignore[assignment]
    days = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=settings.DJANKI_API_TOKEN_MAX_DAYS,
    )


class RotateApiTokenSerializer(serializers.Serializer):
    """Request body for rotating a token."""

    days = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=settings.DJANKI_API_TOKEN_MAX_DAYS,
    )


class TokenListCreateView(APIView):
    """List the caller's tokens or issue a new one."""

    permission_classes = [IsAuthenticated]
    serializer_class = ApiTokenSerializer

    def get(self, request):
        """Return paginated token metadata for the caller."""
        queryset = (
            ApiToken.objects.filter(user=request.user)
            .select_related("user")
            .order_by("-created_at")
        )
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self) or []
        return paginator.get_paginated_response(ApiTokenSerializer(page, many=True).data)

    def post(self, request):
        """Issue a token and return its plaintext key once."""
        serializer = CreateApiTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token, key = create_api_token(
            user=request.user,
            label=serializer.validated_data["label"],
            days=serializer.validated_data.get("days"),
            actor=request.user,
        )
        data = dict(IssuedApiTokenSerializer(token).data)
        data["key"] = key
        return Response(data, status=status.HTTP_201_CREATED)


class TokenRevokeView(APIView):
    """Revoke one of the caller's tokens."""

    permission_classes = [IsAuthenticated]
    serializer_class = ApiTokenSerializer

    def delete(self, request, token_id: int):
        """Revoke the token without revealing its key."""
        token = get_object_or_404(ApiToken, pk=token_id, user=request.user)
        revoke_api_token(token, actor=request.user, reason="user_requested")
        return Response(status=status.HTTP_204_NO_CONTENT)


class TokenRotateView(APIView):
    """Rotate one of the caller's tokens."""

    permission_classes = [IsAuthenticated]
    serializer_class = IssuedApiTokenSerializer

    def post(self, request, token_id: int):
        """Revoke the old token and return the replacement key once."""
        token = get_object_or_404(ApiToken, pk=token_id, user=request.user)
        serializer = RotateApiTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        replacement, key = rotate_api_token(
            token,
            days=serializer.validated_data.get("days"),
            actor=request.user,
        )
        data = dict(IssuedApiTokenSerializer(replacement).data)
        data["key"] = key
        return Response(data, status=status.HTTP_201_CREATED)
