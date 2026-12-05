"""Content garbage collection shared by the CLI and special pages."""

from __future__ import annotations

from dataclasses import dataclass

from apps.core.models.content import Content


@dataclass(frozen=True)
class GcReport:
    """Counts produced by one content garbage-collection pass."""

    orphaned: int
    bytes_reclaimed: int
    deleted: int


def gc_unreferenced_content(*, check_only: bool = False, batch_size: int = 500) -> GcReport:
    """Delete ``Content`` rows with no revision slot, or report them in check mode."""
    orphans = Content.objects.filter(slots__isnull=True)
    total = orphans.count()
    reclaimed_bytes = sum(orphans.values_list("size", flat=True))
    if check_only:
        return GcReport(orphaned=total, bytes_reclaimed=reclaimed_bytes, deleted=0)

    deleted = 0
    while True:
        pks = list(orphans.values_list("pk", flat=True)[:batch_size])
        if not pks:
            break
        deleted_count, _ = Content.objects.filter(pk__in=pks).delete()
        deleted += deleted_count
    return GcReport(orphaned=total, bytes_reclaimed=reclaimed_bytes, deleted=deleted)
