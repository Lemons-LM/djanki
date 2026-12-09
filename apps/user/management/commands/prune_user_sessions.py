"""Delete old session projection rows alongside Django's ``clearsessions``."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.user.services.sessions import prune_sessions


class Command(BaseCommand):
    """Remove expired or revoked session metadata older than the retention window."""

    help = "Delete session projection rows expired or revoked more than 30 days ago."

    def add_arguments(self, parser):
        """Allow a custom retention window in days."""
        parser.add_argument(
            "--days",
            type=int,
            default=30,
            help="Retention window in days (default: 30).",
        )

    def handle(self, *args, **options):
        """Run the pruning pass and report how many rows were removed."""
        cutoff = timezone.now() - timedelta(days=options["days"])
        deleted = prune_sessions(cutoff)
        self.stdout.write(f"Pruned {deleted} session row(s).")
