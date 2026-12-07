from django.apps import AppConfig


class FileConfig(AppConfig):
    name = "apps.file"

    def ready(self):
        """Register the file projections with the core registry."""
        from apps.core.projections import register_page_title_handler, register_projection_sync
        from apps.file.projections import sync_file_title
        from apps.file.services.usage import sync_file_usage_bindings

        register_projection_sync("file_usage", sync_file_usage_bindings)
        register_page_title_handler("file_title", sync_file_title)
