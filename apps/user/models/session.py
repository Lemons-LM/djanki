"""Signed-in browser session projection with device metadata and revocation."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class UserSession(models.Model):
    """One row per signed-in browser session.

    Django's session store remains authoritative for authentication; this row is the
    management and audit projection keyed by ``session_key``. Revoking a row means
    deleting the corresponding Django session, so a revoked browser can no longer
    authenticate on its next request.
    """

    session_key = models.CharField(max_length=40, unique=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wiki_sessions",
    )
    remember = models.BooleanField(default=False)
    user_agent = models.CharField(max_length=512, blank=True)
    device = models.CharField(max_length=120)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=120, blank=True)

    class Meta:
        verbose_name = "User session"
        verbose_name_plural = "User sessions"
        ordering = ["-last_seen_at"]
        indexes = [
            models.Index(
                fields=["user", "revoked_at", "-last_seen_at"],
                name="idx_us_user_active",
            ),
        ]

    @property
    def is_active(self) -> bool:
        """Return whether this session is unrevoked and before its absolute expiry."""
        return self.revoked_at is None and self.expires_at > timezone.now()

    def __str__(self) -> str:
        """Return the device label without exposing the session key."""
        return f"{self.user.get_username()} — {self.device}"
