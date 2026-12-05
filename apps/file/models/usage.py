"""Rebuildable file-usage projection derived from parsed file links."""

from django.db import models
from django.db.models import Q
from django.utils import timezone


class FileUsageBinding(models.Model):
    """One page's use of one file title, with release history.

    Rows are written by the file-usage projection synchronizer on every revision
    and are never deleted; ``released_at IS NULL`` marks an active use.
    """

    page = models.ForeignKey(
        "core.Page",
        on_delete=models.PROTECT,
        related_name="file_usage_bindings",
    )
    namespace = models.PositiveSmallIntegerField(default=6, db_index=True)
    display_title = models.CharField(max_length=255)
    normalized_title = models.CharField(max_length=255, db_index=True)
    created_revision = models.ForeignKey(
        "core.Revision",
        on_delete=models.PROTECT,
        related_name="created_file_usage_bindings",
    )
    released_revision = models.ForeignKey(
        "core.Revision",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="released_file_usage_bindings",
    )
    created_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "File usage binding"
        verbose_name_plural = "File usage bindings"
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["page", "namespace", "normalized_title"],
                condition=Q(released_at__isnull=True),
                name="uniq_active_file_usage_binding",
            ),
        ]
        indexes = [
            models.Index(
                fields=["namespace", "normalized_title", "released_at"],
                name="idx_file_usage_lookup",
            ),
        ]

    def __str__(self) -> str:
        """Return the page and file title."""
        return f"page {self.page_id} uses {self.namespace}:{self.display_title}"
