"""DRF permission classes backed by the core ``can()`` service.

Every class is the same check with a different action name; subclasses only declare
their action so the enforcement logic stays in one place.
"""

from rest_framework.permissions import BasePermission

from apps.core.permissions import can


class PageActionPermission(BasePermission):
    """Base object-permission class; subclasses set ``action``."""

    action = "read"

    def has_permission(self, request, view):
        """Defer page-specific checks to object permission."""
        return True

    def has_object_permission(self, request, view, obj):
        """Check the configured action against the core permission service."""
        return can(request.user, self.action, obj)


class CanReadPage(PageActionPermission):
    """Allow reads according to global and page-level rules."""

    action = "read"


class CanEditPage(PageActionPermission):
    """Allow edits according to global and page-level rules."""

    action = "edit"


class CanMovePage(PageActionPermission):
    """Allow moves according to global and page-level rules."""

    action = "move"


class CanDeletePage(PageActionPermission):
    """Allow deletion according to global and page-level rules."""

    action = "delete"


class CanProtectPage(PageActionPermission):
    """Allow protection changes according to global and page-level rules."""

    action = "protect"
