"""Read-only admin view of the interface-message projection."""

from __future__ import annotations

from django.contrib import admin

from apps.interface.models import InterfaceMessage
from common.admin import ReadOnlyAdmin


@admin.register(InterfaceMessage)
class InterfaceMessageAdmin(ReadOnlyAdmin):
    """Inspect projection rows; edit the source page to change a message."""

    list_display = ("key", "language", "page", "updated_at")
    list_filter = ("language",)
    search_fields = ("key", "text")
    readonly_fields = ("key", "language", "text", "page", "source_revision", "updated_at")
