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

from apps.core.models.content import Content


class Command(BaseCommand):
    """Delete ``Content`` rows with no revision slot and report reclaimed bytes."""

    help = "Delete Content rows that are not referenced by any revision slot."

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the dry-run flag."""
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
        """Scan, report and optionally delete orphaned content rows."""
        check_only: bool = options["check"]
        batch_size: int = options["batch_size"]

        orphans = Content.objects.filter(slots__isnull=True)
        total = orphans.count()
        reclaimed_bytes = sum(orphans.values_list("size", flat=True))

        if check_only:
            self.stdout.write(
                f"{total} orphaned content row(s) would be reclaimed " f"({reclaimed_bytes} bytes)"
            )
            return

        deleted = 0
        while True:
            pks = list(orphans.values_list("pk", flat=True)[:batch_size])
            if not pks:
                break
            deleted_count, _ = Content.objects.filter(pk__in=pks).delete()
            deleted += deleted_count
            self.stdout.write(f"Deleted {deleted} row(s) so far")

        self.stdout.write(
            self.style.SUCCESS(
                f"Content GC complete: {deleted} row(s) deleted, "
                f"{reclaimed_bytes} bytes reclaimed"
            )
        )
