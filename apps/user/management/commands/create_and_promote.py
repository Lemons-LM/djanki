"""Create or promote an account, mirroring MediaWiki createAndPromote.php."""

from __future__ import annotations

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from apps.user.models import WikiUser
from apps.user.services.rights import grant_group
from apps.user.services.system_users import MAINTENANCE_USERNAME, get_system_user

GROUP_FLAGS = (
    ("bureaucrat", "bureaucrat"),
    ("sysop", "sysop"),
    ("interface_admin", "interface-admin"),
    ("suppress", "suppress"),
    ("bot", "bot"),
)


class Command(BaseCommand):
    """Create an account or promote an existing one from the command line.

    This is the Djanki equivalent of ``maintenance/createAndPromote.php``. The
    first account created on an empty wiki receives bureaucrat automatically so
    the wiki never starts with nobody able to grant rights. Every grant is
    attributed to the inactive ``Maintenance script`` account.
    """

    help = "Create or promote an account (MediaWiki createAndPromote.php equivalent)."

    def add_arguments(self, parser):
        """Register the account and group flags."""
        parser.add_argument("username", help="Account name")
        parser.add_argument("--password", default="", help="Password for a new or existing account")
        parser.add_argument("--email", default="", help="Email address")
        parser.add_argument("--reason", default="Maintenance script", help="Grant reason")
        parser.add_argument("--bureaucrat", action="store_true", help="Grant bureaucrat")
        parser.add_argument("--sysop", action="store_true", help="Grant sysop")
        parser.add_argument("--interface-admin", action="store_true", help="Grant interface-admin")
        parser.add_argument("--suppress", action="store_true", help="Grant suppress")
        parser.add_argument("--bot", action="store_true", help="Grant bot")

    def handle(self, *args, **options):
        """Create or update the account and apply the requested groups."""
        username = options["username"].strip()
        if not username:
            raise CommandError("A username is required.")

        user = WikiUser.objects.filter(username__iexact=username).first()
        created = user is None
        if created:
            password = options["password"]
            if not password:
                raise CommandError("--password is required when creating an account.")
            user = WikiUser.objects.create_user(
                username=username,
                email=options["email"].strip(),
                password=password,
            )
            base_group, _ = Group.objects.get_or_create(name="user")
            user.groups.add(base_group)

        assert user is not None
        if options["email"]:
            user.email = options["email"].strip()
            user.save(update_fields=["email"])
        if options["password"] and not created:
            user.set_password(options["password"])
            user.save(update_fields=["password"])

        groups = {group for flag, group in GROUP_FLAGS if options[flag]}
        if (
            created
            and not WikiUser.objects.exclude(pk=user.pk)
            .filter(is_deleted=False, is_active=True)
            .exists()
        ):
            if not WikiUser.objects.filter(
                groups__name="bureaucrat",
                is_deleted=False,
                is_active=True,
            ).exists():
                groups.add("bureaucrat")

        actor = get_system_user(MAINTENANCE_USERNAME)
        for group in sorted(groups):
            grant_group(
                user=user,
                group_name=group,
                granted_by=actor,
                reason=options["reason"],
            )

        action = "Created" if created else "Updated"
        joined = ", ".join(sorted(groups)) or "no new groups"
        self.stdout.write(self.style.SUCCESS(f"{action} {user.get_username()}: {joined}."))
