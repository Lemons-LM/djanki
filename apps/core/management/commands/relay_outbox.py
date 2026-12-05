"""Deliver pending transactional-outbox events to the configured sink."""

from django.core.management.base import BaseCommand

from apps.core.services.outbox import relay_outbox, resolve_sink


class Command(BaseCommand):
    """Drain the outbox once, in id order."""

    help = "Deliver pending outbox events to the configured sink."

    def add_arguments(self, parser) -> None:
        """Add the limit and sink override options."""
        parser.add_argument("--limit", type=int, default=100, help="Maximum events to deliver.")
        parser.add_argument(
            "--sink",
            default=None,
            help="Dotted path to a sink callable; defaults to DJANKI_OUTBOX_SINK.",
        )

    def handle(self, *args, **options) -> None:
        """Run one relay pass and report the delivered count."""
        sink = resolve_sink(options["sink"]) if options["sink"] else None
        delivered = relay_outbox(limit=options["limit"], sink=sink)
        self.stdout.write(f"Delivered {delivered} outbox event(s).")
