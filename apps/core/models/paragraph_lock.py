"""Paragraph-level editing locks anchored to a revision and paragraph content."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class ParagraphLock(models.Model):
    """An exclusive editing claim on one paragraph of a page.

    Locks anchor to paragraph content: ``base_revid`` records the revision the
    holder was viewing when claiming, and ``paragraph_sha1`` pins the text of the
    paragraph at claim time. A lock stays valid while the paragraph text is
    unchanged, even if the page advances to a new revision; once the paragraph
    content changes the lock is void and no longer blocks anyone. Locks only
    constrain the paragraph-level edit channel; full-page ``edit_page`` edits
    ignore them.
    """

    page = models.ForeignKey(
        "Page",
        on_delete=models.PROTECT,
        related_name="paragraph_locks",
        verbose_name="Page",
    )
    paragraph_index = models.PositiveIntegerField(verbose_name="段落序号")
    paragraph_sha1 = models.CharField(max_length=40, verbose_name="段落 SHA-1")
    base_revid = models.PositiveBigIntegerField(verbose_name="锚定修订")
    holder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="paragraph_locks",
        verbose_name="Holder",
    )
    holder_name = models.CharField(max_length=150, blank=True, default="")
    holder_ip = models.GenericIPAddressField(null=True, blank=True)
    acquired_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(verbose_name="Expires at")
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Paragraph lock"
        verbose_name_plural = "Paragraph locks"
        ordering = ["page", "paragraph_index", "-acquired_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["page", "paragraph_index"],
                condition=models.Q(released_at__isnull=True),
                name="uniq_active_paragraph_lock",
            ),
        ]
        indexes = [
            models.Index(
                fields=["page", "released_at"],
                name="idx_paragraph_lock_page_active",
            ),
        ]

    def __str__(self):
        return f"lock p{self.page_id}#{self.paragraph_index} by {self.holder_name}"

    @property
    def is_expired(self) -> bool:
        """Return whether the lock TTL has passed."""
        return timezone.now() >= self.expires_at

    @property
    def is_active(self) -> bool:
        """Return whether the lock is unreleased and unexpired."""
        return self.released_at is None and not self.is_expired
