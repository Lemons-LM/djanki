"""File upload and metadata serializers."""

from rest_framework import serializers

from apps.file.models import File, FileRevision


class FileRevisionSerializer(serializers.ModelSerializer):
    """Immutable metadata for one uploaded content version."""

    class Meta:
        model = FileRevision
        fields = [
            "id",
            "revision_number",
            "original_name",
            "mime_type",
            "size",
            "sha1",
            "uploaded_by",
            "comment",
            "uploaded_at",
        ]


class FileSerializer(serializers.ModelSerializer):
    """Current file metadata without exposing its storage key."""

    current_revision = serializers.IntegerField(source="current_revision_id", read_only=True)

    class Meta:
        model = File
        fields = [
            "id",
            "title",
            "namespace",
            "original_name",
            "mime_type",
            "size",
            "sha1",
            "revision_count",
            "current_revision",
            "uploaded_by",
            "is_deleted",
            "created_at",
        ]


class FileUploadSerializer(serializers.Serializer):
    """Multipart file upload input."""

    file = serializers.FileField()
    title = serializers.CharField(required=False, max_length=255)
    base_revision = serializers.IntegerField(required=False, min_value=1)
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class MoveFileSerializer(serializers.Serializer):
    """Input for changing a file's title."""

    new_title = serializers.CharField(max_length=255)
