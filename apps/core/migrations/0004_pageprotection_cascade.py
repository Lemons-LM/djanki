from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_remove_page_protection_pageprotection_protectionlog"),
    ]

    operations = [
        migrations.AddField(
            model_name="pageprotection",
            name="cascade",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="protectionlog",
            name="old_cascade",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="protectionlog",
            name="new_cascade",
            field=models.BooleanField(default=False),
        ),
    ]
