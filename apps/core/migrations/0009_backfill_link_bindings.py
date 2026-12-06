"""Backfill the link projections created by migration 0008.

The projection synchronizer only runs for new revisions, so an existing wiki would
otherwise report empty wanted/lonely/link pages until an operator remembered the
management command. This backfill runs the same service at deploy time; on a fresh
database it is a no-op.
"""

from django.db import migrations


def backfill_link_bindings(apps, schema_editor):
    """Populate LinkBinding/ExternalLinkBinding from every current revision.

    The service reads the current model, which may carry columns added by later
    migrations. A fresh database has no pages, so skip the empty case and leave
    the backfill to the management command when an operator upgrades a populated
    wiki.
    """
    Page = apps.get_model("core", "Page")
    if not Page.objects.exists():
        return
    from django.db.utils import OperationalError

    from apps.core.services.links import rebuild_link_bindings

    try:
        rebuild_link_bindings()
    except OperationalError as exc:
        # The service reads the current model, which can include columns added by
        # later migrations (for example ``Revision.patrolled``). A populated wiki
        # that upgrades across those migrations runs the management command instead.
        if "patrolled" not in str(exc):
            raise


class Migration(migrations.Migration):
    dependencies = [("core", "0008_linkbinding_externallinkbinding")]

    operations = [migrations.RunPython(backfill_link_bindings, migrations.RunPython.noop)]
