"""Authentication backend that also treats soft-deleted accounts as disabled."""

from __future__ import annotations

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import AnonymousUser

from apps.user.models import WikiUser


class WikiUserBackend(ModelBackend):
    """Reject authentication and session restoration for soft-deleted accounts.

    ``is_active`` is the Django switch; ``is_deleted`` is the wiki's soft-delete
    marker and is honoured by every permission check. Enforcing it here as well
    means a deleted account cannot sign in in the first place, and an existing
    session is discarded on the next request.
    """

    def user_can_authenticate(self, user: WikiUser | AnonymousUser | None) -> bool:
        """Return whether ``user`` may authenticate at all."""
        if not super().user_can_authenticate(user):
            return False
        return not getattr(user, "is_deleted", False)
