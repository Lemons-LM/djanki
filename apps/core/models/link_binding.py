"""Rebuildable link and external-link projections."""

from django.db import models
from django.utils import timezone


class LinkBinding(models.Model):
    """A live page's reference to a target title.

    Rows are never deleted. ``released_at IS NULL`` marks an active reference;
    resolution is always joined against active ``TitleBinding`` rows, so a title
    created, moved or deleted later needs no rewrite here.
    """

    KIND_LINK = "link"
    KIND_TRANSCLUSION = "transclusion"
    KIND_CHOICES = [
        (KIND_LINK, "Link"),
        (KIND_TRANSCLUSION, "Transclusion"),
    ]

    source_page = models.ForeignKey(
        "Page",
        on_delete=models.PROTECT,
        related_name="link_bindings",
        verbose_name="Source page",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    namespace = models.PositiveSmallIntegerField(default=0, db_index=True)
    display_title = models.CharField(max_length=255)
    normalized_title = models.CharField(max_length=255, db_index=True)
    created_revision = models.ForeignKey(
        "Revision",
        on_delete=models.PROTECT,
        related_name="created_link_bindings",
    )
    released_revision = models.ForeignKey(
        "Revision",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="released_link_bindings",
    )
    created_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "Link binding"
        verbose_name_plural = "Link bindings"
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_page", "kind", "namespace", "normalized_title"],
                condition=models.Q(released_at__isnull=True),
                name="uniq_active_link_binding",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=["link", "transclusion"]),
                name="link_binding_kind_valid",
            ),
        ]
        indexes = [
            models.Index(
                fields=["kind", "namespace", "normalized_title", "released_at"],
                name="idx_link_active_target",
            ),
            models.Index(
                fields=["source_page", "released_at"],
                name="idx_link_source_active",
            ),
        ]

    def __str__(self):
        """Return a concise source-to-target description."""
        return f"page {self.source_page_id} {self.kind} {self.namespace}:{self.display_title}"


class ExternalLinkBinding(models.Model):
    """A live page's reference to an absolute external URL."""

    source_page = models.ForeignKey(
        "Page",
        on_delete=models.PROTECT,
        related_name="external_link_bindings",
        verbose_name="Source page",
    )
    url = models.CharField(max_length=2048)
    created_revision = models.ForeignKey(
        "Revision",
        on_delete=models.PROTECT,
        related_name="created_external_link_bindings",
    )
    released_revision = models.ForeignKey(
        "Revision",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="released_external_link_bindings",
    )
    created_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "External link binding"
        verbose_name_plural = "External link bindings"
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_page", "url"],
                condition=models.Q(released_at__isnull=True),
                name="uniq_active_external_link_binding",
            ),
        ]
        indexes = [
            models.Index(fields=["url", "released_at"], name="idx_external_url_active"),
        ]

    def __str__(self):
        """Return the source page and URL."""
        return f"page {self.source_page_id} -> {self.url}"
