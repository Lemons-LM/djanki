"""Automatic promotion to the ``autoconfirmed`` group."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone

from apps.core.models.revision import Revision
from apps.core.models.site import SiteConfig


def autoconfirm_thresholds() -> tuple[int, int]:
    """Return the configured account-age days and edit-count thresholds."""
    site = SiteConfig.get_solo()
    return site.autoconfirm_age_days, site.autoconfirm_edit_count


def maybe_autoconfirm(user) -> bool:
    """Promote ``user`` to ``autoconfirmed`` when both thresholds are met.

    The check is idempotent and never demotes: once a user is in the group, this
    returns ``False`` and does nothing. Deleted, inactive and anonymous users are
    ignored. Returns whether the group was added.
    """
    if not getattr(user, "pk", None) or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_deleted", False) or not getattr(user, "is_active", True):
        return False
    if user.groups.filter(name="autoconfirmed").exists():
        return False

    age_days, edit_count = autoconfirm_thresholds()
    if age_days > 0 and timezone.now() - user.date_joined < timedelta(days=age_days):
        return False
    edits = Revision.objects.filter(author=user, deleted=False).count()
    if edits < edit_count:
        return False

    group = Group.objects.filter(name="autoconfirmed").first()
    if group is None:
        return False
    user.groups.add(group)
    return True


def autoconfirm_after_edit(*, actor=None, **_context) -> None:
    """Named hook callback: try promotion after a page is created or edited."""
    if actor is not None:
        maybe_autoconfirm(actor)
