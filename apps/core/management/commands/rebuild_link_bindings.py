"""Rebuild link and external-link projections from current revisions."""

from django.core.management.base import BaseCommand

from apps.core.services.links import rebuild_link_bindings


class Command(BaseCommand):
    """Reconcile LinkBinding/ExternalLinkBinding rows with page content."""

    help = "Rebuild the link projections from current revisions."

    def add_arguments(self, parser):
        """Add a dry-run flag."""
        parser.add_argument(
            "--check",
            action="store_true",
            dest="check_only",
            help="Report differences without writing.",
        )

    def handle(self, *args, **options):
        """Run the rebuild and print the report."""
        report = rebuild_link_bindings(check_only=options["check_only"])
        self.stdout.write(
            "pages={pages_scanned} released={released} created={created} drift={drift}".format(
                **report.__dict__
            )
        )
