from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Core"

    def ready(self):
        """Register the link projections with the core registry."""
        from apps.core.projections import register_projection_sync
        from apps.core.services.links import sync_link_bindings

        register_projection_sync("link_bindings", sync_link_bindings)
