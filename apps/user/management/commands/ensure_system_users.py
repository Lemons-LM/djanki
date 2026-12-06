"""Create the inactive Maintenance script and MediaWiki default accounts."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.user.services.system_users import ensure_system_users


class Command(BaseCommand):
    """Ensure the system identities used by maintenance and default content."""

    help = "Create the inactive Maintenance script and MediaWiki default accounts."

    def handle(self, *args, **options):
        """Create both accounts and report whether each is login-capable."""
        for username, user in ensure_system_users().items():
            state = "active" if user.is_active else "inactive"
            self.stdout.write(f"{username}: {state}")
