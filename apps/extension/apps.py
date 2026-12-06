from django.apps import AppConfig


class ExtensionConfig(AppConfig):
    name = "apps.extension"

    def ready(self):
        """Load configured and entry-point plugins into the shared hook registry."""
        from apps.extension.plugins import load_plugins

        load_plugins()
