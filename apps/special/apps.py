from django.apps import AppConfig


class SpecialConfig(AppConfig):
    name = "apps.special"

    def ready(self):
        """Register the unified operation logger and the listing catalogue."""
        from apps.core.hooks import register_hook
        from apps.special.services.catalog import CATALOG
        from apps.special.services.listings import LISTINGS
        from apps.special.services.operations import record_operation

        register_hook("operation", "special.operation_log", record_operation)
        LISTINGS.update(CATALOG)
