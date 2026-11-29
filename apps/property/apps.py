from django.apps import AppConfig


class PropertyConfig(AppConfig):
    name = "apps.property"

    def ready(self):
        """Register category bindings as a projection synced on every revision."""
        from apps.core.projections import register_projection_sync
        from apps.property.services.categories import sync_category_bindings

        register_projection_sync("category_bindings", sync_category_bindings)
