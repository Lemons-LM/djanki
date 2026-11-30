"""Unified query model for wiki write operations."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class OperationLog(models.Model):
    """An append-only event describing a completed domain operation."""

    event = models.CharField(_("Event"), max_length=32, db_index=True)
    target_type = models.CharField(_("Target type"), max_length=32, db_index=True)
    target_id = models.PositiveBigIntegerField(
        _("Target ID"), null=True, blank=True, db_index=True
    )
    target_title = models.CharField(
        _("Target title"), max_length=255, blank=True, default="", db_index=True
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="operation_logs",
        verbose_name=_("Actor"),
    )
    actor_name = models.CharField(_("Actor name"), max_length=150, blank=True, default="")
    reason = models.CharField(_("Reason"), max_length=500, blank=True, default="")
    details = models.JSONField(_("Details"), default=dict, blank=True)
    created_at = models.DateTimeField(_("Created at"), default=timezone.now, db_index=True)

    class Meta:
        verbose_name = _("Operation log")
        verbose_name_plural = _("Operation logs")
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(
                fields=["target_type", "target_id", "-created_at"],
                name="idx_operation_target_time",
            ),
        ]

    def __str__(self):
        """Return the event and target summary."""
        target = self.target_title or f"{self.target_type} {self.target_id or ''}".strip()
        return f"{self.event}: {target}"
