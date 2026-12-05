from django.apps import AppConfig


class FileConfig(AppConfig):
    name = "apps.file"

    def ready(self):
        """Register the file-usage projection with the core registry."""
        from apps.core.projections import register_projection_sync
        from apps.file.services.usage import sync_file_usage_bindings

        register_projection_sync("file_usage", sync_file_usage_bindings)
