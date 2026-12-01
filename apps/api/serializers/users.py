"""User and block serializers."""

from rest_framework import serializers

from apps.user.models import Block


class BlockSerializer(serializers.ModelSerializer):
    """A block history row."""

    target_username = serializers.CharField(source="target.username", read_only=True)
    target_label = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    autoblock_source: serializers.PrimaryKeyRelatedField = serializers.PrimaryKeyRelatedField(
        read_only=True
    )

    class Meta:
        model = Block
        fields = [
            "id",
            "target",
            "target_username",
            "target_ip",
            "target_range",
            "target_label",
            "blocked_by",
            "blocked_by_name",
            "reason",
            "start_at",
            "expires_at",
            "unblocked_at",
            "unblocked_by_name",
            "unblock_reason",
            "autoblock",
            "autoblock_source",
            "soft",
            "no_create",
            "is_active",
            "created_at",
        ]


class BlockUserSerializer(serializers.Serializer):
    """Input for blocking a user."""

    reason = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    autoblock = serializers.BooleanField(required=False, default=False)
    no_create = serializers.BooleanField(required=False, default=False)


class PlaceBlockSerializer(serializers.Serializer):
    """Input for blocking any target kind: a user, an IP or a CIDR range.

    Exactly one target field must be present.
    """

    target_user_id = serializers.IntegerField(required=False)
    target_ip = serializers.IPAddressField(required=False, allow_blank=True)
    target_range = serializers.CharField(required=False, allow_blank=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    autoblock = serializers.BooleanField(required=False, default=False)
    soft = serializers.BooleanField(required=False, default=False)
    no_create = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        """Require exactly one target field with a non-empty value."""
        targets = {
            "user": attrs.get("target_user_id"),
            "ip": attrs.get("target_ip") or None,
            "range": attrs.get("target_range") or None,
        }
        present = {kind for kind, value in targets.items() if value is not None}
        if len(present) != 1:
            raise serializers.ValidationError(
                "Provide exactly one of target_user_id, target_ip, target_range"
            )
        attrs["target_kind"] = present.pop()
        if attrs["target_kind"] == "user" and attrs.get("soft", False):
            raise serializers.ValidationError({"soft": "Soft blocks apply only to IP targets"})
        return attrs


class LiftBlockSerializer(serializers.Serializer):
    """Input for lifting blocks by target."""

    target_user_id = serializers.IntegerField(required=False)
    target_ip = serializers.IPAddressField(required=False, allow_blank=True)
    target_range = serializers.CharField(required=False, allow_blank=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        """Require exactly one target field with a non-empty value."""
        targets = {
            "user": attrs.get("target_user_id"),
            "ip": attrs.get("target_ip") or None,
            "range": attrs.get("target_range") or None,
        }
        present = {kind for kind, value in targets.items() if value is not None}
        if len(present) != 1:
            raise serializers.ValidationError(
                "Provide exactly one of target_user_id, target_ip, target_range"
            )
        attrs["target_kind"] = present.pop()
        return attrs


class UnblockUserSerializer(serializers.Serializer):
    """Input for unblocking a user."""

    reason = serializers.CharField(required=False, allow_blank=True, default="")
