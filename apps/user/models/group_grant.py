"""Append-only user-group grants with optional expiry."""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.models import Group
from django.db import models
from django.db.models import Q, QuerySet
from django.utils import timezone


class GroupGrant(models.Model):
    """One grant of a group to a user.

    Grants are append-only: changing a group's expiry updates the active row,
    revoking writes revocation fields, and re-granting creates a new row. Django's
    ``user.groups`` remains the permission-check source of truth and is kept in
    sync by :mod:`apps.user.services.rights`.

    A grant is active when it has not been revoked and has not expired. Groups
    assigned outside this table (for example through the Django admin) carry no
    grant and are therefore never removed by a sync.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_grants",
    )
    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="grants",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="issued_group_grants",
    )
    granted_by_name = models.CharField(max_length=150, blank=True, default="")
    granted_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    reason = models.CharField(max_length=255, blank=True, default="")

    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revoked_group_grants",
    )
    revoked_by_name = models.CharField(max_length=150, blank=True, default="")
    revoke_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        verbose_name = "Group grant"
        verbose_name_plural = "Group grants"
        ordering = ["-granted_at", "-id"]
        indexes = [
            models.Index(fields=["user", "group"], name="idx_groupgrant_user_group"),
        ]

    def __str__(self) -> str:
        """Return the user, group and active state."""
        state = "active" if self.is_active else "inactive"
        return f"{self.user.get_username()} -> {self.group.name} ({state})"

    @property
    def is_active(self) -> bool:
        """Return whether the grant currently confers its group."""
        return self.revoked_at is None and (
            self.expires_at is None or self.expires_at > timezone.now()
        )

    @classmethod
    def active(cls) -> QuerySet["GroupGrant"]:
        """Return every grant currently in force."""
        now = timezone.now()
        return cls.objects.filter(revoked_at__isnull=True).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        )

    @classmethod
    def active_for(cls, user) -> QuerySet["GroupGrant"]:
        """Return the active grants for ``user``."""
        if not getattr(user, "pk", None):
            return cls.objects.none()
        return cls.active().filter(user=user).select_related("group")
