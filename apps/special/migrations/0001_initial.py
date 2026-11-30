import django.db.models.deletion
import django.utils.timezone
import django.utils.translation
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="OperationLog",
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
                (
                    "event",
                    models.CharField(
                        db_index=True,
                        max_length=32,
                        verbose_name=django.utils.translation.gettext_lazy("Event"),
                    ),
                ),
                (
                    "target_type",
                    models.CharField(
                        db_index=True,
                        max_length=32,
                        verbose_name=django.utils.translation.gettext_lazy("Target type"),
                    ),
                ),
                (
                    "target_id",
                    models.PositiveBigIntegerField(
                        blank=True,
                        db_index=True,
                        null=True,
                        verbose_name=django.utils.translation.gettext_lazy("Target ID"),
                    ),
                ),
                (
                    "target_title",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        default="",
                        max_length=255,
                        verbose_name=django.utils.translation.gettext_lazy("Target title"),
                    ),
                ),
                (
                    "actor_name",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=150,
                        verbose_name=django.utils.translation.gettext_lazy("Actor name"),
                    ),
                ),
                (
                    "reason",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=500,
                        verbose_name=django.utils.translation.gettext_lazy("Reason"),
                    ),
                ),
                (
                    "details",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        verbose_name=django.utils.translation.gettext_lazy("Details"),
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        db_index=True,
                        default=django.utils.timezone.now,
                        verbose_name=django.utils.translation.gettext_lazy("Created at"),
                    ),
                ),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="operation_logs",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name=django.utils.translation.gettext_lazy("Actor"),
                    ),
                ),
            ],
            options={
                "verbose_name": django.utils.translation.gettext_lazy("Operation log"),
                "verbose_name_plural": django.utils.translation.gettext_lazy("Operation logs"),
                "ordering": ["-created_at", "-pk"],
                "indexes": [
                    models.Index(
                        fields=["target_type", "target_id", "-created_at"],
                        name="idx_operation_target_time",
                    ),
                ],
            },
        ),
    ]
