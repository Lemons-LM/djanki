"""Rebuild the file-usage projection from current revisions."""

from django.core.management.base import BaseCommand

from apps.file.services.usage import rebuild_file_usage_bindings


class Command(BaseCommand):
    """Reconcile FileUsageBinding rows with parsed file links."""

    help = "Rebuild the file-usage projection from current revisions."

    def add_arguments(self, parser) -> None:
        """Add a dry-run flag."""
        parser.add_argument(
            "--check",
            action="store_true",
            dest="check_only",
            help="Report differences without writing.",
        )

    def handle(self, *args, **options) -> None:
        """Run the rebuild and print the report."""
        report = rebuild_file_usage_bindings(check_only=options["check_only"])
        self.stdout.write(
            "pages={pages_scanned} released={released} created={created}".format(**report.__dict__)
        )
