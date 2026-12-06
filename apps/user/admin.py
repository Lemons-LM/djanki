"""User admin registration."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from common.admin import ReadOnlyAdmin
from apps.user.models import Block, BotCredential, GroupGrant, UserPreferences, WikiUser


@admin.register(WikiUser)
class WikiUserAdmin(UserAdmin):
    """Expose wiki-specific user fields in the standard user admin."""

    fieldsets = tuple(UserAdmin.fieldsets or ()) + (
        (
            "Wiki profile",
            {
                "fields": (
                    "phone",
                    "real_name",
                    "email_confirmed_at",
                    "is_deleted",
                )
            },
        ),
    )
    list_display = (
        "username",
        "email",
        "real_name",
        "is_staff",
        "is_blocked_now",
        "is_deleted",
    )

    @admin.display(boolean=True, description="Blocked now")
    def is_blocked_now(self, obj):
        """Return whether the user has an active block."""
        return obj.is_currently_blocked


@admin.register(Block)
class BlockAdmin(ReadOnlyAdmin):
    """Read-only block history; block/unblock through services."""

    list_display = (
        "id",
        "target",
        "blocked_by_name",
        "reason",
        "start_at",
        "expires_at",
        "unblocked_at",
        "autoblock",
        "soft",
        "no_create",
    )
    list_filter = ("autoblock", "soft", "no_create", "is_deleted")
    search_fields = ("target__username", "blocked_by_name", "reason", "unblock_reason")
    readonly_fields = (
        "target",
        "blocked_by",
        "blocked_by_name",
        "reason",
        "start_at",
        "expires_at",
        "unblocked_at",
        "unblocked_by",
        "unblocked_by_name",
        "unblock_reason",
        "autoblock",
        "autoblock_source",
        "soft",
        "no_create",
        "is_deleted",
        "created_at",
    )


@admin.register(UserPreferences)
class UserPreferencesAdmin(admin.ModelAdmin):
    """Allow staff to inspect and correct stored preferences."""

    list_display = ("user", "language", "timezone", "rc_days", "rc_limit", "updated_at")
    search_fields = ("user__username",)
    raw_id_fields = ("user",)


@admin.register(GroupGrant)
class GroupGrantAdmin(ReadOnlyAdmin):
    """Read-only grant history; grants change through the rights service."""

    list_display = (
        "user",
        "group",
        "granted_by_name",
        "granted_at",
        "expires_at",
        "revoked_at",
    )
    list_filter = ("group", "revoked_at", "expires_at")
    search_fields = ("user__username", "granted_by_name", "revoked_by_name", "reason")
    readonly_fields = (
        "user",
        "group",
        "granted_by",
        "granted_by_name",
        "granted_at",
        "expires_at",
        "reason",
        "revoked_at",
        "revoked_by",
        "revoked_by_name",
        "revoke_reason",
    )


@admin.register(BotCredential)
class BotCredentialAdmin(ReadOnlyAdmin):
    """Read-only credential metadata; plaintext secrets are never displayed."""

    list_display = ("credential_id", "user", "name", "created_at", "expires_at", "revoked_at")
    list_filter = ("revoked_at", "expires_at")
    search_fields = ("user__username", "name")
    readonly_fields = (
        "credential_id",
        "user",
        "name",
        "password_hash",
        "created_by",
        "created_at",
        "expires_at",
        "revoked_at",
        "last_used_at",
    )
