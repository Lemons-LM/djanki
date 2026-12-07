"""Create missing file description pages and report title drift."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.core.constants import ContentModel
from apps.core.models.page import Page
from apps.core.models.title_binding import TitleBinding
from apps.core.namespaces import FILE
from apps.core.services.content import default_properties
from apps.core.services.pages import create_page
from apps.core.titles import normalize_title
from apps.file.models import File
from apps.file.services.description import description_page


class Command(BaseCommand):
    """Backfill description pages for uploaded files."""

    help = "Create description pages for files that lack one, or report drift."

    def add_arguments(self, parser) -> None:
        """Register the actor and reporting flags."""
        parser.add_argument(
            "--user",
            dest="username",
            help="Acting username (default: the earliest active superuser).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be created without writing.",
        )
        parser.add_argument(
            "--check",
            action="store_true",
            help="Report missing pages and drift, exiting non-zero; writes nothing.",
        )

    def handle(self, *args, **options) -> None:
        """Create or report description pages for active files."""
        missing, blocked = self._missing_files()
        orphans = self._orphan_description_pages()

        if options["check"]:
            self._report("missing description page", missing)
            self._report("title occupied", blocked)
            self._report("description page without file", orphans)
            if missing or blocked or orphans:
                raise CommandError(
                    f"{len(missing)} missing, {len(blocked)} occupied, "
                    f"{len(orphans)} orphan description page(s)"
                )
            self.stdout.write(self.style.SUCCESS("Every file has a description page."))
            return

        if not missing:
            self.stdout.write(self.style.SUCCESS("Every file has a description page."))
            return
        if options["dry_run"]:
            for file_record in missing:
                self.stdout.write(f"would create: File:{file_record.title}")
            return

        author = self._author(options.get("username"))
        created = 0
        for file_record in missing:
            create_page(
                title=file_record.title,
                namespace=FILE,
                main_content="",
                author=author,
                properties=default_properties(file_record.title),
                content_model=ContentModel.MARKDOWN,
                comment=f"Backfill description for File:{file_record.title}",
            )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Created {created} description page(s)."))

    def _missing_files(self) -> tuple[list[File], list[File]]:
        """Return (creatable, blocked) active files without a description page."""
        missing: list[File] = []
        blocked: list[File] = []
        for file_record in File.objects.filter(is_deleted=False).order_by("title", "pk"):
            if description_page(file_record.title) is not None:
                continue
            normalized = normalize_title(file_record.title, FILE)
            occupied = TitleBinding.objects.filter(
                namespace=FILE,
                normalized_title=normalized.key,
                released_at__isnull=True,
            ).exists()
            (blocked if occupied else missing).append(file_record)
        return missing, blocked

    def _orphan_description_pages(self) -> list[Page]:
        """Return non-redirect namespace-6 pages with no matching active file."""
        titles = set(File.objects.filter(is_deleted=False).values_list("title", flat=True))
        pages = Page.objects.filter(
            namespace=FILE,
            is_deleted=False,
            redirect_target__isnull=True,
        ).order_by("pk")
        return [page for page in pages if page.primary_title not in titles]

    def _report(self, label: str, rows) -> None:
        """Write one line per row with the supplied label."""
        for row in rows:
            title = getattr(row, "title", None) or getattr(row, "primary_title", str(row))
            self.stdout.write(f"{label}: {title}")

    def _author(self, username: str | None):
        """Return the acting user, defaulting to the earliest active superuser."""
        user_model = get_user_model()
        if username:
            try:
                return user_model.objects.get(username=username, is_active=True)
            except user_model.DoesNotExist as exc:
                raise CommandError(f"No active user named {username!r}") from exc
        author = (
            user_model.objects.filter(is_active=True, is_superuser=True)
            .order_by("pk")
            .first()
        )
        if author is None:
            raise CommandError("No active superuser exists; pass --user")
        return author
