"""Read-only admin view of the interface-message projection."""

from __future__ import annotations

from django.contrib import admin

from apps.interface.models import InterfaceMessage


@admin.register(InterfaceMessage)
class InterfaceMessageAdmin(admin.ModelAdmin):
    """Inspect projection rows; edit the source page to change a message."""

    list_display = ("key", "language", "page", "updated_at")
    list_filter = ("language",)
    search_fields = ("key", "text")
    readonly_fields = ("key", "language", "text", "page", "source_revision", "updated_at")

    def has_add_permission(self, request) -> bool:
        """Projection rows are created by the revision synchronizer, not here."""
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        """Rows are read-only; the MediaWiki-namespace page is the source of truth."""
        return False
