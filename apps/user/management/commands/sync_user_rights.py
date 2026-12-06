"""Synchronize Django group membership with expiring group grants."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.user.services.rights import expire_group_grants


class Command(BaseCommand):
    """Apply expiring grants and report how many users changed."""

    help = "Remove expired user-group grants and synchronize group membership."

    def handle(self, *args, **options):
        """Run the expiry sweep and print the affected user count."""
        count = expire_group_grants()
        self.stdout.write(self.style.SUCCESS(f"Synchronized {count} user(s)."))
