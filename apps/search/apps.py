from django.apps import AppConfig


class SearchConfig(AppConfig):
    name = "apps.search"

    def ready(self):
        """Register the search-document revision synchronizer."""
        from apps.core.projections import register_projection_sync
        from apps.search.services.index import sync_search_document

        register_projection_sync("search_documents", sync_search_document)
