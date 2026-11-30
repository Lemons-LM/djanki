"""Bot credential provisioning serializers."""

from rest_framework import serializers


class CreateBotCredentialSerializer(serializers.Serializer):
    """Input for issuing a named bot credential."""

    user_id = serializers.IntegerField(min_value=1)
    name = serializers.CharField(max_length=80)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class BotCredentialIssuedSerializer(serializers.Serializer):
    """One-time credential response; the secret is never persisted in plaintext."""

    credential_id = serializers.UUIDField()
    user_id = serializers.IntegerField()
    name = serializers.CharField()
    secret = serializers.CharField()
    expires_at = serializers.DateTimeField(allow_null=True)
