"""Rebuild the page search index."""

from django.core.management.base import BaseCommand, CommandError

from apps.search.services.index import rebuild_search_index


class Command(BaseCommand):
    """Rebuild or inspect the current-page search projection."""

    help = "Rebuild page search documents from current revisions"

    def add_arguments(self, parser):
        """Add the optional no-write drift-check mode."""
        parser.add_argument("--check", action="store_true")

    def handle(self, *args, **options):
        """Run the index rebuild or report projection differences."""
        changes = rebuild_search_index(check_only=options["check"])
        if options["check"]:
            self.stdout.write(f"Search document differences: {changes}")
            if changes:
                raise CommandError("Search index is out of date")
            return
        self.stdout.write(self.style.SUCCESS(f"Rebuilt search index; prior count {changes}."))
