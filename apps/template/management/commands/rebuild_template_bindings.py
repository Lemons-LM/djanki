"""Rebuild template transclusion bindings."""

from django.core.management.base import BaseCommand, CommandError

from apps.template.services.projections import rebuild_template_bindings


class Command(BaseCommand):
    """Rebuild the template transclusion projection."""

    help = "Rebuild template transclusion bindings from current page revisions"

    def add_arguments(self, parser):
        """Add the optional no-write check mode."""
        parser.add_argument("--check", action="store_true")

    def handle(self, *args, **options):
        """Rebuild the bindings or report projection drift."""
        changes = rebuild_template_bindings(check_only=options["check"])
        if options["check"]:
            self.stdout.write(f"Template binding count difference: {changes}")
            if changes:
                raise CommandError("Template binding projection is out of date")
            return
        self.stdout.write(self.style.SUCCESS(f"Rebuilt template bindings; prior count {changes}."))
