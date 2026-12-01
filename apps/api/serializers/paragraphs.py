"""Paragraph editing, locking and merge-proposal serializers."""

from rest_framework import serializers

from apps.core.models.merge_proposal import MergeProposal, MergeProposalItem
from apps.core.models.paragraph_lock import ParagraphLock


class ParagraphLockSerializer(serializers.ModelSerializer):
    """An active paragraph lock."""

    holder = serializers.CharField(source="holder_name", read_only=True)

    class Meta:
        model = ParagraphLock
        fields = ["paragraph_index", "holder", "base_revid", "acquired_at", "expires_at"]


class ParagraphSerializer(serializers.Serializer):
    """One paragraph of a revision's main slot with its lock state."""

    paragraph_index = serializers.IntegerField(read_only=True)
    text = serializers.CharField(read_only=True)
    sha1 = serializers.CharField(read_only=True)
    lock = ParagraphLockSerializer(allow_null=True, read_only=True)


class ClaimParagraphLockSerializer(serializers.Serializer):
    """Input for claiming an exclusive paragraph lock."""

    paragraph_index = serializers.IntegerField(min_value=0)
    base_revid = serializers.IntegerField()
    ttl_seconds = serializers.IntegerField(required=False, default=None, min_value=1)


class ParagraphOpSerializer(serializers.Serializer):
    """One paragraph change: modify (``text``), delete, or insert."""

    index = serializers.IntegerField(min_value=0)
    text = serializers.CharField(required=False, allow_blank=True)
    deleted = serializers.BooleanField(required=False, default=False)
    insert = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        """Enforce the op shape: exactly one of modify, delete, insert."""
        insert = attrs.get("insert", False)
        deleted = attrs.get("deleted", False)
        text = attrs.get("text")
        if insert and deleted:
            raise serializers.ValidationError("An operation cannot insert and delete at once")
        if insert and text is None:
            raise serializers.ValidationError("Inserted paragraphs require text")
        if not insert and not deleted and text is None:
            raise serializers.ValidationError("Paragraph modifications require text")
        if deleted and text is not None:
            raise serializers.ValidationError("Deleted paragraphs cannot carry text")
        return attrs


class EditParagraphsSerializer(serializers.Serializer):
    """Input for a paragraph-level edit submission."""

    base_revid = serializers.IntegerField()
    paragraphs = ParagraphOpSerializer(many=True)
    comment = serializers.CharField(required=False, allow_blank=True, default="")
    minor = serializers.BooleanField(required=False, default=False)
    bot = serializers.BooleanField(required=False, default=False)
    apply = serializers.BooleanField(required=False, default=False)

    def validate_paragraphs(self, value):
        """Require at least one paragraph change."""
        if not value:
            raise serializers.ValidationError("At least one paragraph change is required")
        return value


class MergeProposalItemSerializer(serializers.ModelSerializer):
    """One paragraph change inside a merge proposal, with its review state."""

    class Meta:
        model = MergeProposalItem
        fields = [
            "id",
            "paragraph_index",
            "change_type",
            "conflict",
            "base_text",
            "proposed_text",
            "decision",
            "decided_name",
            "decided_at",
        ]


class MergeProposalSerializer(serializers.ModelSerializer):
    """An auto-generated paragraph merge result pending editorial review."""

    proposer = serializers.CharField(source="proposer_name", read_only=True)
    applied_revid = serializers.IntegerField(
        source="applied_revision_id", read_only=True, allow_null=True
    )
    items = MergeProposalItemSerializer(many=True, read_only=True)

    class Meta:
        model = MergeProposal
        fields = [
            "id",
            "page_id",
            "proposer",
            "base_revid",
            "target_revid",
            "status",
            "comment",
            "applied_revid",
            "created_at",
            "decided_at",
            "items",
        ]


class DecideProposalItemSerializer(serializers.Serializer):
    """One per-paragraph review decision."""

    item_id = serializers.IntegerField()
    decision = serializers.ChoiceField(choices=["adopted", "rejected"])


class DecideProposalSerializer(serializers.Serializer):
    """Input for reviewing a merge proposal's paragraphs."""

    items = DecideProposalItemSerializer(many=True)

    def validate_items(self, value):
        """Require at least one decision."""
        if not value:
            raise serializers.ValidationError("At least one decision is required")
        return value


class ApplyProposalSerializer(serializers.Serializer):
    """Input for applying a merge proposal's adopted paragraphs."""

    comment = serializers.CharField(required=False, allow_blank=True, default="")
