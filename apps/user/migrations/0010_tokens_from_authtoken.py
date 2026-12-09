"""Copy legacy ``rest_framework.authtoken`` rows into ``user.ApiToken``."""

from datetime import timedelta

from django.db import migrations
from django.utils import timezone

MIGRATED_TOKEN_DAYS = 180
"""Lifetime granted to tokens migrated from the legacy table."""


def copy_legacy_tokens(apps, schema_editor):
    """Copy existing authtoken rows, skipping databases without the legacy table."""
    connection = schema_editor.connection
    if "authtoken_token" not in connection.introspection.table_names():
        return
    ApiToken = apps.get_model("user", "ApiToken")
    WikiUser = apps.get_model("user", "WikiUser")
    user_ids = set(WikiUser.objects.values_list("pk", flat=True))
    expires_at = timezone.now() + timedelta(days=MIGRATED_TOKEN_DAYS)
    with connection.cursor() as cursor:
        cursor.execute("SELECT key, user_id FROM authtoken_token")
        rows = cursor.fetchall()
    for key, user_id in rows:
        if user_id not in user_ids:
            continue
        ApiToken.objects.update_or_create(
            key=key,
            defaults={
                "user_id": user_id,
                "label": "Migrated token",
                "expires_at": expires_at,
                "created_ip": None,
            },
        )


class Migration(migrations.Migration):
    """Copy legacy token rows after the lifecycle models exist."""

    dependencies = [
        ("user", "0009_sessions_tokens_and_auth_events"),
    ]

    operations = [
        migrations.RunPython(copy_legacy_tokens, migrations.RunPython.noop),
    ]
