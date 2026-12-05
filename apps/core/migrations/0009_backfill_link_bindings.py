"""Backfill the link projections created by migration 0008.

The projection synchronizer only runs for new revisions, so an existing wiki would
otherwise report empty wanted/lonely/link pages until an operator remembered the
management command. This backfill runs the same service at deploy time; on a fresh
database it is a no-op.
"""

from django.db import migrations


def backfill_link_bindings(apps, schema_editor):
    """Populate LinkBinding/ExternalLinkBinding from every current revision."""
    from apps.core.services.links import rebuild_link_bindings

    rebuild_link_bindings()


class Migration(migrations.Migration):
    dependencies = [("core", "0008_linkbinding_externallinkbinding")]

    operations = [migrations.RunPython(backfill_link_bindings, migrations.RunPython.noop)]
