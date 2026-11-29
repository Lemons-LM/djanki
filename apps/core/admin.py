"""Core model admin registrations."""

from django.contrib import admin

from common.admin import ReadOnlyAdmin, ReadOnlyInlineAdmin
from apps.core.models import (
    Content,
    Page,
    PageProtection,
    ProtectionLog,
    Revision,
    RevisionSlot,
    SiteConfig,
    TitleBinding,
)


class RevisionSlotInline(ReadOnlyInlineAdmin):
    """Read-only inline showing a revision's slots."""

    model = RevisionSlot
    readonly_fields = ("role", "content")


@admin.register(Content)
class ContentAdmin(ReadOnlyAdmin):
    """Read-only view of immutable content rows."""

    list_display = ("id", "content_model", "sha1", "size", "created_at")
    search_fields = ("sha1",)
    readonly_fields = (
        "content_model",
        "data",
        "sha1",
        "size",
        "created_at",
    )


@admin.register(Revision)
class RevisionAdmin(ReadOnlyAdmin):
    """Read-only revision history."""

    list_display = (
        "id",
        "page",
        "page_rev_number",
        "author",
        "created_at",
        "comment",
        "deleted",
        "suppressed",
    )
    list_filter = ("deleted", "suppressed", "minor", "bot")
    search_fields = ("comment", "author_name")
    inlines = [RevisionSlotInline]
    readonly_fields = (
        "page",
        "page_rev_number",
        "parent_revision",
        "author",
        "author_name",
        "author_ip",
        "comment",
        "created_at",
        "minor",
        "bot",
        "deleted",
        "suppressed",
    )


class PageProtectionInline(ReadOnlyInlineAdmin):
    """Read-only inline of current protection rows."""

    model = PageProtection
    readonly_fields = (
        "action",
        "level",
        "expires_at",
        "set_by",
        "set_by_name",
        "set_at",
        "reason",
    )


class ProtectionLogInline(ReadOnlyInlineAdmin):
    """Read-only inline of protection change history."""

    model = ProtectionLog
    readonly_fields = (
        "action",
        "old_level",
        "new_level",
        "expires_at",
        "reason",
        "changed_by",
        "changed_by_name",
        "changed_at",
        "revision",
    )


@admin.register(Page)
class PageAdmin(ReadOnlyAdmin):
    """Page state overview; writes go through services."""

    inlines = [PageProtectionInline, ProtectionLogInline]
    list_display = (
        "id",
        "display_title",
        "namespace",
        "current_revision",
        "is_redirect",
        "is_deleted",
        "is_suppressed",
        "updated_at",
    )
    list_filter = ("namespace", "is_deleted", "is_suppressed")
    search_fields = ("title_bindings__display_title",)
    readonly_fields = (
        "namespace",
        "current_revision",
        "revision_count",
        "redirect_target",
        "is_deleted",
        "is_suppressed",
        "created_at",
        "updated_at",
    )

    @admin.display(description="Primary title")
    def display_title(self, obj):
        """Return the active primary title."""
        return obj.primary_title


@admin.register(PageProtection)
class PageProtectionAdmin(ReadOnlyAdmin):
    """Read-only current protection rows."""

    list_display = ("id", "page", "action", "level", "expires_at", "set_by_name", "set_at")
    list_filter = ("action", "level")
    readonly_fields = (
        "page",
        "action",
        "level",
        "expires_at",
        "set_by",
        "set_by_name",
        "set_at",
        "reason",
    )


@admin.register(ProtectionLog)
class ProtectionLogAdmin(ReadOnlyAdmin):
    """Read-only protection change history."""

    list_display = (
        "id",
        "page",
        "action",
        "old_level",
        "new_level",
        "changed_by_name",
        "changed_at",
    )
    list_filter = ("action", "old_level", "new_level")
    readonly_fields = (
        "page",
        "action",
        "old_level",
        "new_level",
        "expires_at",
        "reason",
        "changed_by",
        "changed_by_name",
        "changed_at",
        "revision",
    )


@admin.register(TitleBinding)
class TitleBindingAdmin(ReadOnlyAdmin):
    """Read-only title binding history."""

    list_display = (
        "id",
        "page",
        "display_title",
        "namespace",
        "is_primary",
        "is_active",
        "created_at",
        "released_at",
    )
    list_filter = ("namespace", "is_primary")
    search_fields = ("display_title", "normalized_title")
    readonly_fields = (
        "page",
        "namespace",
        "display_title",
        "normalized_title",
        "is_primary",
        "created_revision",
        "released_revision",
        "created_at",
        "released_at",
    )

    @admin.display(boolean=True, description="Active")
    def is_active(self, obj):
        """Return whether the binding is active."""
        return obj.is_active


@admin.register(SiteConfig)
class SiteConfigAdmin(ReadOnlyAdmin):
    """Singleton site configuration."""

    list_display = ("id", "site_name", "anonymous_read", "updated_at")
