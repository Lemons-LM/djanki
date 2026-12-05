"""Content garbage collection: delete unreferenced content-addressed rows.

``Content`` rows are shared by revision slots and deduplicated by hash. Orphan rows
(normally the residue of failed imports or historical bugs) have no slot pointing at
them and can be reclaimed. The command never touches rows referenced by any slot —
``RevisionSlot.content`` is ``on_delete=PROTECT`` anyway, so a stray reference fails
loudly instead of corrupting history.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.core.services.gc import gc_unreferenced_content


class Command(BaseCommand):
    """Delete ``Content`` rows with no revision slot and report reclaimed bytes."""

    help = "Delete Content rows that are not referenced by any revision slot."

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the dry-run and batch-size flags."""
        parser.add_argument(
            "--check",
            action="store_true",
            help="Only report what would be deleted, without deleting.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="Number of rows to delete per batch (default: 500).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Run the GC service and print its report."""
        report = gc_unreferenced_content(
            check_only=options["check"],
            batch_size=options["batch_size"],
        )
        if options["check"]:
            self.stdout.write(
                f"{report.orphaned} orphaned content row(s) would be reclaimed "
                f"({report.bytes_reclaimed} bytes)"
            )
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Content GC complete: {report.deleted} row(s) deleted, "
                f"{report.bytes_reclaimed} bytes reclaimed"
            )
        )
