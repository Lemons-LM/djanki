import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("file", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FileRevision",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("revision_number", models.PositiveIntegerField()),
                ("storage_key", models.CharField(max_length=512, unique=True)),
                ("original_name", models.CharField(max_length=255)),
                ("mime_type", models.CharField(blank=True, default="", max_length=127)),
                ("size", models.PositiveBigIntegerField(default=0)),
                ("sha1", models.CharField(db_index=True, max_length=40)),
                ("comment", models.CharField(blank=True, default="", max_length=500)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                (
                    "file",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="revisions",
                        to="file.file",
                    ),
                ),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="file_revisions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "File revision",
                "verbose_name_plural": "File revisions",
                "ordering": ["-revision_number"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("file", "revision_number"),
                        name="uniq_file_revision_number",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="file",
            name="revision_count",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="file",
            name="current_revision",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="current_for_files",
                to="file.filerevision",
            ),
        ),
        migrations.AddConstraint(
            model_name="file",
            constraint=models.UniqueConstraint(
                condition=Q(("is_deleted", False)),
                fields=("namespace", "title"),
                name="uniq_active_file_title",
            ),
        ),
    ]
