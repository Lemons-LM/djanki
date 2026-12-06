"""Rebuild the interface-message projection from MediaWiki-namespace pages."""

from django.core.management.base import BaseCommand

from apps.interface.services.projection import rebuild_interface_messages


class Command(BaseCommand):
    """Reconcile InterfaceMessage rows with current page revisions."""

    help = "Rebuild the interface message projection from MediaWiki-namespace pages."

    def add_arguments(self, parser) -> None:
        """Add a dry-run flag."""
        parser.add_argument(
            "--check",
            action="store_true",
            dest="check_only",
            help="Report drift without writing.",
        )

    def handle(self, *args, **options) -> None:
        """Run the rebuild and print the report."""
        result = rebuild_interface_messages(check_only=options["check_only"])
        label = "drift" if options["check_only"] else "rows_replaced"
        self.stdout.write(f"{label}={result}")
