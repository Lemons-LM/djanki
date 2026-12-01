"""Bot credential management API views."""

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.credentials import (
    BotCredentialIssuedSerializer,
    CreateBotCredentialSerializer,
)
from apps.user.exceptions import UserNotFound
from apps.user.services.credentials import create_bot_credential, revoke_bot_credential


class BotCredentialCreateView(APIView):
    """Issue a one-time bot secret to a bot-enabled user."""

    serializer_class = CreateBotCredentialSerializer

    def post(self, request):
        """Create a named credential; return its secret only in this response."""
        serializer = CreateBotCredentialSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user_model = get_user_model()
        try:
            user = user_model.objects.get(pk=data["user_id"])
        except user_model.DoesNotExist as exc:
            raise UserNotFound(details={"user_id": data["user_id"]}) from exc
        credential, secret = create_bot_credential(
            user=user,
            actor=request.user,
            name=data["name"],
            expires_at=data.get("expires_at"),
        )
        response_data = {
            "credential_id": credential.credential_id,
            "user_id": credential.user_id,
            "name": credential.name,
            "secret": secret,
            "expires_at": credential.expires_at,
        }
        return Response(
            BotCredentialIssuedSerializer(response_data).data,
            status=status.HTTP_201_CREATED,
        )


class BotCredentialRevokeView(APIView):
    """Revoke one bot credential by its public UUID."""

    def delete(self, request, credential_id):
        """Disable a credential without revealing or changing its stored hash."""
        credential = revoke_bot_credential(
            credential_id=credential_id,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
