"""Auto-generated paragraph merge results pending editorial adoption."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.constants import MergeChangeType, MergeDecision, MergeProposalStatus


class MergeProposal(models.Model):
    """A paragraph-level merge result computed from a stale-base paragraph edit.

    When an editor submits paragraph changes against an outdated ``base_revid``,
    the service merges the changes three-way into the current revision and stores
    the per-paragraph result here instead of writing a revision, so later editors
    can review and adopt or reject each paragraph. ``base_revid`` is the revision
    the proposer edited from and ``target_revid`` the revision the merge was
    computed against.
    """

    page = models.ForeignKey(
        "Page",
        on_delete=models.PROTECT,
        related_name="merge_proposals",
        verbose_name="Page",
    )
    proposer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="merge_proposals",
        verbose_name="Proposer",
    )
    proposer_name = models.CharField(max_length=150, blank=True, default="")
    proposer_ip = models.GenericIPAddressField(null=True, blank=True)
    base_revid = models.PositiveBigIntegerField(verbose_name="Base revid")
    target_revid = models.PositiveBigIntegerField(verbose_name="Target revid")
    status = models.CharField(
        max_length=16,
        choices=MergeProposalStatus.choices,
        default=MergeProposalStatus.PENDING,
        db_index=True,
    )
    applied_revision = models.ForeignKey(
        "Revision",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="merge_proposals",
        verbose_name="Applied revision",
    )
    comment = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Merge proposal"
        verbose_name_plural = "Merge proposals"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["page", "status"],
                name="idx_merge_proposal_page_status",
            ),
        ]

    def __str__(self):
        return f"merge proposal #{self.pk} on p{self.page_id} ({self.status})"


class MergeProposalItem(models.Model):
    """One paragraph change inside a :class:`MergeProposal`.

    ``base_text`` pins the paragraph text at ``base_revid`` and
    ``paragraph_index`` is the paragraph's position in that base revision;
    ``proposed_text`` is the submitter's new text (``None`` for deletions).
    ``conflict`` marks changes that overlapped concurrent edits, and
    ``decision`` records the later editor's review verdict.
    """

    proposal = models.ForeignKey(
        MergeProposal,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Proposal",
    )
    paragraph_index = models.PositiveIntegerField(verbose_name="段落序号")
    change_type = models.CharField(max_length=16, choices=MergeChangeType.choices)
    conflict = models.BooleanField(default=False)
    base_text = models.TextField(blank=True, default="")
    proposed_text = models.TextField(null=True, blank=True)
    decision = models.CharField(
        max_length=16,
        choices=MergeDecision.choices,
        default=MergeDecision.PENDING,
        db_index=True,
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="merge_proposal_decisions",
        verbose_name="Decided by",
    )
    decided_name = models.CharField(max_length=150, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Merge proposal item"
        verbose_name_plural = "Merge proposal items"
        ordering = ["proposal", "paragraph_index", "id"]

    def __str__(self):
        return (
            f"item #{self.pk} proposal={self.proposal_id} "
            f"index={self.paragraph_index} ({self.change_type})"
        )
