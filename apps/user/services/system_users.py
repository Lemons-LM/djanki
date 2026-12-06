"""Inactive system accounts used by maintenance scripts and default content.

MediaWiki attributes unattended work to ``Maintenance script`` and initial
content to ``MediaWiki default``. Djanki keeps the same two identities: they are
inactive, cannot authenticate, hold no groups, and exist so grant and operation
rows carry a stable actor name instead of an empty string.
"""

from __future__ import annotations

from django.db import transaction

from apps.user.models import WikiUser

MAINTENANCE_USERNAME = "Maintenance script"
"""Actor for unattended maintenance commands."""

DEFAULT_USERNAME = "MediaWiki default"
"""Actor for default content and installer-style writes."""

SYSTEM_USERNAMES = (MAINTENANCE_USERNAME, DEFAULT_USERNAME)
"""Every system account this module owns."""


@transaction.atomic
def get_system_user(username: str) -> WikiUser:
    """Return an inactive system account, creating it when it does not exist.

    An existing active account with the same name is returned unchanged rather
    than silently disabled; callers can report the collision.
    """
    user, created = WikiUser.objects.get_or_create(
        username=username,
        defaults={"is_active": False},
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    return user


@transaction.atomic
def ensure_system_users() -> dict[str, WikiUser]:
    """Create both system accounts and return them keyed by username."""
    return {username: get_system_user(username) for username in SYSTEM_USERNAMES}


__all__ = [
    "DEFAULT_USERNAME",
    "MAINTENANCE_USERNAME",
    "SYSTEM_USERNAMES",
    "ensure_system_users",
    "get_system_user",
]
