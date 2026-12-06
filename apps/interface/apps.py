from django.apps import AppConfig


class InterfaceConfig(AppConfig):
    name = "apps.interface"
    verbose_name = "Interface"

    def ready(self):
        """Register the interface-message projection with the core registry."""
        from apps.core.projections import (
            register_projection_release,
            register_projection_sync,
        )
        from apps.interface.services.projection import (
            release_interface_messages,
            sync_interface_messages,
        )

        register_projection_sync("interface_messages", sync_interface_messages)
        register_projection_release("interface_messages", release_interface_messages)
