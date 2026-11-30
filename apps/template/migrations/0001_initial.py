import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("core", "0004_pageprotection_cascade"),
    ]

    operations = [
        migrations.CreateModel(
            name="TemplateBinding",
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
                ("normalized_title", models.CharField(max_length=255)),
                ("display_title", models.CharField(max_length=255)),
                ("updated_at", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "source_page",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="template_bindings",
                        to="core.page",
                    ),
                ),
                (
                    "source_revision",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="template_bindings",
                        to="core.revision",
                    ),
                ),
                (
                    "template_page",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="transcluded_from",
                        to="core.page",
                    ),
                ),
            ],
            options={
                "verbose_name": "Template binding",
                "verbose_name_plural": "Template bindings",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("source_page", "template_page"),
                        name="uniq_template_binding",
                    ),
                ],
                "indexes": [
                    models.Index(
                        fields=["template_page", "source_page"],
                        name="idx_template_target_source",
                    ),
                ],
            },
        ),
    ]
