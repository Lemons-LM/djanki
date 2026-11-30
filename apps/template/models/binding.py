"""Rebuildable source-to-template transclusion bindings."""

from django.db import models
from django.utils import timezone


class TemplateBinding(models.Model):
    """A current page's reference to a resolved template page."""

    source_page = models.ForeignKey(
        "core.Page",
        on_delete=models.CASCADE,
        related_name="template_bindings",
    )
    template_page = models.ForeignKey(
        "core.Page",
        on_delete=models.PROTECT,
        related_name="transcluded_from",
    )
    source_revision = models.ForeignKey(
        "core.Revision",
        on_delete=models.CASCADE,
        related_name="template_bindings",
    )
    normalized_title = models.CharField(max_length=255)
    display_title = models.CharField(max_length=255)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Template binding"
        verbose_name_plural = "Template bindings"
        constraints = [
            models.UniqueConstraint(
                fields=["source_page", "template_page"],
                name="uniq_template_binding",
            ),
        ]
        indexes = [
            models.Index(
                fields=["template_page", "source_page"],
                name="idx_template_target_source",
            ),
        ]

    def __str__(self):
        """Return a concise source-to-template description."""
        return f"page {self.source_page_id} transcludes page {self.template_page_id}"
