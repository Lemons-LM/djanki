"""Promote the first active account when a wiki has no bureaucrat."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.user.models import WikiUser
from apps.user.services.rights import grant_group
from apps.user.services.system_users import MAINTENANCE_USERNAME, get_system_user


class Command(BaseCommand):
    """Bootstrap the first bureaucrat for an existing wiki.

    MediaWiki's installer promotes the first account; a wiki migrated from a
    state without a bureaucrat needs the same safety net. The grant is attributed
    to the inactive ``Maintenance script`` account.
    """

    help = "Promote the first active account to bureaucrat when none exists."

    def handle(self, *args, **options):
        """Grant bureaucrat to the oldest active account, if needed."""
        if WikiUser.objects.filter(
            groups__name="bureaucrat",
            is_deleted=False,
            is_active=True,
        ).exists():
            self.stdout.write("A bureaucrat already exists; nothing to do.")
            return

        first = WikiUser.objects.filter(is_deleted=False, is_active=True).order_by("pk").first()
        if first is None:
            raise CommandError("No active account exists; create one first.")

        grant_group(
            user=first,
            group_name="bureaucrat",
            granted_by=get_system_user(MAINTENANCE_USERNAME),
            reason="Bootstrap first bureaucrat",
        )
        self.stdout.write(self.style.SUCCESS(f"Promoted {first.get_username()} to bureaucrat."))
