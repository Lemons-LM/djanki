from django.apps import AppConfig


class UserConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.user"
    verbose_name = "Users"

    def ready(self):
        """Register group seeding, login signals and edit hooks."""
        from apps.core.hooks import register_hook

        from . import groups  # noqa: F401
        from . import signals  # noqa: F401
        from .hooks import watch_after_change
        from .services.autoconfirm import autoconfirm_after_edit

        register_hook("page.created", "user.autoconfirm", autoconfirm_after_edit)
        register_hook("page.edited", "user.autoconfirm", autoconfirm_after_edit)
        register_hook("page.created", "user.watch", watch_after_change)
        register_hook("page.edited", "user.watch", watch_after_change)
