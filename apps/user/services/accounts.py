"""Account creation for self-service registration."""

from __future__ import annotations

from django.contrib.auth.models import Group
from django.db import transaction

from apps.core.models import SiteConfig
from apps.user.exceptions import InvalidRegistration
from apps.user.models import Block, WikiUser

DEFAULT_GROUP = "user"
"""Group every self-service account joins so it holds ``core.read`` by default."""

MIN_PASSWORD_LENGTH = 8
"""Shortest password accepted at registration and in the change-password form.

Deliberately a policy of this service rather than of Django's validators, so the
browser and API accept the same minimum even when no email address is confirmed.
"""

MAX_USERNAME_LENGTH = 150


@transaction.atomic
def register_user(
    *, username: str, password: str, email: str = "", ip: str | None = None
) -> WikiUser:
    """Create an account when the site allows open registration.

    The new account joins the base ``user`` group, so it can read and edit right
    away instead of holding no permissions. The caller authenticates afterwards;
    this service never starts a session. Raises ``InvalidRegistration`` when
    registration is closed, the username is taken, the address carries a
    ``no-create`` block, or the password is shorter than ``MIN_PASSWORD_LENGTH``.
    """
    clean_username = username.strip()
    if not SiteConfig.get_solo().open_registration:
        raise InvalidRegistration("Registration is closed on this wiki.")
    if ip and Block.blocks_account_creation_for_ip(ip):
        raise InvalidRegistration("Account creation is blocked for this address.")
    if not clean_username:
        raise InvalidRegistration("Choose a username.")
    if len(clean_username) > MAX_USERNAME_LENGTH:
        raise InvalidRegistration("That username is too long.")
    if WikiUser.objects.filter(username__iexact=clean_username).exists():
        raise InvalidRegistration("That username is already taken.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidRegistration(
            f"Use at least {MIN_PASSWORD_LENGTH} characters for the password."
        )
    user = WikiUser.objects.create_user(
        username=clean_username,
        email=email.strip(),
        password=password,
    )
    # A bare account holds no permissions, so every read would be denied. New
    # self-service accounts start in the base group, mirroring MediaWiki.
    group, _ = Group.objects.get_or_create(name=DEFAULT_GROUP)
    user.groups.add(group)
    return user
