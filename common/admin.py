"""Shared admin base classes.

Services own every domain write; the admin is a read-only operations console. These
bases centralize that policy so each ModelAdmin only declares its list/filter
configuration.
"""

from __future__ import annotations

from django.contrib import admin


class ReadOnlyAdmin(admin.ModelAdmin):
    """A ModelAdmin that never adds, changes or deletes rows."""

    def has_add_permission(self, request):
        """Rows are created by services, not the admin."""
        return False

    def has_change_permission(self, request, obj=None):
        """Rows are immutable or maintained by services."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Rows are never hard-deleted from the admin."""
        return False


class ReadOnlyInlineAdmin(admin.TabularInline):
    """An inline that only renders existing rows."""

    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        """Rows are created by services, not the admin."""
        return False
