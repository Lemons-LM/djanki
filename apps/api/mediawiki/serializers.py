"""Input validation for the supported MediaWiki action API subset."""

from collections.abc import Mapping

from rest_framework import serializers


class MediaWikiActionSerializer(serializers.Serializer):
    """Validate query, parse, edit, move, delete and undelete parameters."""

    action = serializers.ChoiceField(
        choices=["query", "parse", "edit", "move", "delete", "undelete"]
    )
    format = serializers.ChoiceField(choices=["json"], required=False)
    title = serializers.CharField(required=False)
    page = serializers.CharField(required=False)
    namespace = serializers.IntegerField(required=False, default=0)
    text = serializers.CharField(required=False, allow_blank=True)
    baserevid = serializers.IntegerField(required=False, min_value=1)
    comment = serializers.CharField(required=False, allow_blank=True, default="")
    minor = serializers.BooleanField(required=False, default=False)
    bot = serializers.BooleanField(required=False, default=False)
    from_title = serializers.CharField(required=False)
    to_title = serializers.CharField(required=False)
    noredirect = serializers.BooleanField(required=False, default=False)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    prop = serializers.CharField(required=False, default="info")
    rvlimit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=500)
    rvprop = serializers.CharField(
        required=False,
        default="ids|timestamp|user|comment|size|flags",
    )
    list = serializers.CharField(required=False, default="")
    aplimit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=500)
    srlimit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=500)
    srsearch = serializers.CharField(required=False, allow_blank=True, default="")
    rclimit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=500)
    pssearch = serializers.CharField(required=False, allow_blank=True, default="")
    pslimit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=500)
    letype = serializers.CharField(required=False, allow_blank=True, default="")
    lelimit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=500)
    apcontinue = serializers.CharField(required=False, allow_blank=True, default="")
    pscontinue = serializers.CharField(required=False, allow_blank=True, default="")
    srcontinue = serializers.IntegerField(required=False, default=0, min_value=0)
    rccontinue = serializers.IntegerField(required=False, default=0, min_value=0)
    lecontinue = serializers.IntegerField(required=False, default=0, min_value=0)

    def to_internal_value(self, data):
        """Map the MediaWiki ``from``/``to`` keys and drop the ``continue`` marker.

        ``from``, ``to`` and ``continue`` cannot be field names, and
        ``Field.get_value`` reads only ``field_name`` from input — ``source`` remaps
        serialization output, not deserialization input.
        """
        if isinstance(data, Mapping) and ("from" in data or "to" in data or "continue" in data):
            # Index (not dict()) so QueryDict inputs keep their single-value form.
            remapped = {key: data[key] for key in data}
            if "from" in remapped:
                remapped.setdefault("from_title", remapped.pop("from"))
            if "to" in remapped:
                remapped.setdefault("to_title", remapped.pop("to"))
            # The generic continuation marker is metadata, not a field.
            remapped.pop("continue", None)
            data = remapped
        return super().to_internal_value(data)

    SUPPORTED_PROPS = frozenset({"info", "revisions", "categories", "links"})
    SUPPORTED_RVPROPS = frozenset(
        {"ids", "timestamp", "user", "comment", "size", "flags", "content"}
    )
    SUPPORTED_LISTS = frozenset(
        {"allpages", "search", "recentchanges", "prefixsearch", "logevents"}
    )

    def _csv_set(self, raw: str) -> set[str]:
        """Split a pipe- or comma-separated MediaWiki parameter value."""
        tokens = raw.replace("|", ",").split(",")
        return {token.strip() for token in tokens if token.strip()}

    def validate(self, attrs):
        """Require the parameters appropriate to the selected action."""
        allowed_parameters = {*self.fields, "from", "to", "continue"}
        unsupported = set(self.initial_data) - allowed_parameters
        if unsupported:
            raise serializers.ValidationError({"unsupported_parameters": sorted(unsupported)})
        list_modules: set[str] = set()
        if attrs["action"] == "query":
            list_modules = self._csv_set(attrs["list"])
            unknown_lists = list_modules - self.SUPPORTED_LISTS
            if unknown_lists:
                raise serializers.ValidationError({"list": sorted(unknown_lists)})
            if "search" in list_modules and not attrs["srsearch"].strip():
                raise serializers.ValidationError({"srsearch": "Search requires a query."})
            if "prefixsearch" in list_modules and not attrs["pssearch"].strip():
                raise serializers.ValidationError({"pssearch": "Prefix search requires a query."})
            props = self._csv_set(attrs["prop"])
            unknown_props = props - self.SUPPORTED_PROPS
            if unknown_props:
                raise serializers.ValidationError({"prop": sorted(unknown_props)})
            rvprops = self._csv_set(attrs["rvprop"])
            unknown_rvprops = rvprops - self.SUPPORTED_RVPROPS
            if unknown_rvprops:
                raise serializers.ValidationError({"rvprop": sorted(unknown_rvprops)})
            attrs["prop_set"] = props
            attrs["rvprop_set"] = rvprops
            attrs["list_set"] = list_modules
        elif attrs["list"]:
            raise serializers.ValidationError({"list": "List modules are query-only."})
        if attrs["action"] == "parse" and "page" not in attrs and "title" not in attrs:
            raise serializers.ValidationError({"page": "Parse requires a page or title."})
        required_fields = {
            "query": () if list_modules else ("title",),
            "parse": (),
            "edit": ("title", "text", "baserevid"),
            "move": ("from_title", "to_title", "baserevid"),
            "delete": ("title",),
            "undelete": ("title",),
        }[attrs["action"]]
        missing = [field for field in required_fields if field not in attrs]
        if missing:
            raise serializers.ValidationError(
                {field: "This field is required for this action." for field in missing}
            )
        return attrs
