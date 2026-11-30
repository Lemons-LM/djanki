import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("user", "0004_block_target_ip_block_target_range_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="wikiuser",
            name="last_used_ip",
            field=models.GenericIPAddressField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="block",
            name="autoblock_source",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="derived_ip_blocks",
                to="user.block",
            ),
        ),
        migrations.AddField(
            model_name="block",
            name="soft",
            field=models.BooleanField(default=False),
        ),
    ]
