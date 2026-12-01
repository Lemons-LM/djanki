"""Input validation for the supported MediaWiki action API subset."""

from rest_framework import serializers


class MediaWikiActionSerializer(serializers.Serializer):
    """Validate query, edit and move action parameters."""

    action = serializers.ChoiceField(choices=["query", "edit", "move"])
    format = serializers.ChoiceField(choices=["json"], required=False)
    title = serializers.CharField(required=False)
    namespace = serializers.IntegerField(required=False, default=0)
    text = serializers.CharField(required=False, allow_blank=True)
    baserevid = serializers.IntegerField(required=False, min_value=1)
    comment = serializers.CharField(required=False, allow_blank=True, default="")
    minor = serializers.BooleanField(required=False, default=False)
    bot = serializers.BooleanField(required=False, default=False)
    from_title = serializers.CharField(source="from", required=False)
    to_title = serializers.CharField(source="to", required=False)
    noredirect = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        """Require the parameters appropriate to the selected action."""
        allowed_parameters = {*self.fields, "from", "to"}
        unsupported = set(self.initial_data) - allowed_parameters
        if unsupported:
            raise serializers.ValidationError(
                {"unsupported_parameters": sorted(unsupported)}
            )
        required_fields = {
            "query": ("title",),
            "edit": ("title", "text", "baserevid"),
            "move": ("from", "to", "baserevid"),
        }[attrs["action"]]
        missing = [field for field in required_fields if field not in attrs]
        if missing:
            raise serializers.ValidationError(
                {field: "This field is required for this action." for field in missing}
            )
        return attrs
