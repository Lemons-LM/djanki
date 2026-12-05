"""Push the full search snapshot to the Rust search service."""

from django.core.management.base import BaseCommand

from apps.search.services.remote import get_client, rebuild_remote_search_index


class Command(BaseCommand):
    """Reset and repopulate the remote search index."""

    help = "Reset the remote search index and push every visible current page."

    def handle(self, *args, **options) -> None:
        """Run the rebuild and report the pushed document count."""
        if get_client() is None:
            self.stderr.write("DJANKI_SEARCH_SERVICE_URL is not configured.")
            return
        pushed = rebuild_remote_search_index()
        self.stdout.write(f"pushed={pushed}")
