"""Rebuildable current-page search documents."""

from django.db import models
from django.utils import timezone


class SearchDocument(models.Model):
    """Searchable snapshot of one live page's current revision."""

    page = models.OneToOneField(
        "core.Page",
        on_delete=models.CASCADE,
        related_name="search_document",
    )
    source_revision = models.ForeignKey(
        "core.Revision",
        on_delete=models.CASCADE,
        related_name="search_documents",
    )
    title = models.CharField(max_length=255, db_index=True)
    searchable_text = models.TextField()
    snippet_text = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "Search document"
        verbose_name_plural = "Search documents"

    def __str__(self):
        """Return the indexed title."""
        return self.title
