from django.apps import AppConfig


class TemplateConfig(AppConfig):
    name = "apps.template"

    def ready(self):
        """Register template bindings and cascade protection with core."""
        from apps.core.projections import (
            register_cascade_protection_resolver,
            register_projection_sync,
        )
        from apps.template.services.projections import (
            cascading_protection_levels,
            sync_template_bindings,
        )

        register_projection_sync("template_bindings", sync_template_bindings)
        register_cascade_protection_resolver(
            "template_transclusion",
            cascading_protection_levels,
        )
