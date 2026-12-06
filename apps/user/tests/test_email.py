"""Tests for confirmation, reset and user-to-user email."""

import re

import pytest
from django.contrib.auth.models import Group
from django.core import mail
from django.utils import timezone

from apps.core.models.site import SiteConfig
from apps.user.exceptions import EmailUnavailable
from apps.user.services.email import (
    confirm_email,
    email_available,
    send_email_confirmation,
    send_password_reset,
    send_user_email,
)
from apps.user.services.preferences import get_preferences

pytestmark = pytest.mark.django_db


def _confirmation_token(body: str) -> str:
    """Extract the token from the confirmation message body."""
    match = re.search(r"http://testserver/confirm-email/(\S+)", body)
    assert match is not None
    return match.group(1)


def test_email_confirmation_replaces_the_address(plain_user):
    """A confirmation link stores the new address and marks it confirmed."""
    send_email_confirmation(
        user=plain_user,
        new_email="alice@example.com",
        confirm_url="http://testserver/confirm-email/",
    )
    assert len(mail.outbox) == 1

    confirmed = confirm_email(_confirmation_token(str(mail.outbox[0].body)))

    assert confirmed.email == "alice@example.com"
    assert confirmed.email_confirmed_at is not None


def test_password_reset_sends_one_message(plain_user):
    """A reset request sends the supplied URL to the account address."""
    plain_user.email = "alice@example.com"
    plain_user.save(update_fields=["email"])

    send_password_reset(user=plain_user, reset_url="http://testserver/password-reset/x/y/")

    assert len(mail.outbox) == 1
    assert "http://testserver/password-reset/x/y/" in mail.outbox[0].body


def test_user_to_user_email_respects_confirmation_and_opt_out(user, plain_user):
    """The sender must be confirmed; the recipient can opt out."""
    sender = plain_user
    sender.email = "sender@example.com"
    sender.email_confirmed_at = timezone.now()
    sender.save(update_fields=["email", "email_confirmed_at"])
    sender.groups.add(Group.objects.get(name="autoconfirmed"))
    user.email = "target@example.com"
    user.save(update_fields=["email"])

    send_user_email(sender=sender, target=user, subject="Hello", body="A message")
    assert len(mail.outbox) == 1
    assert "target@example.com" in mail.outbox[0].to

    preferences = get_preferences(user)
    preferences.email_allow = False
    preferences.save(update_fields=["email_allow"])
    with pytest.raises(EmailUnavailable):
        send_user_email(sender=sender, target=user, subject="Again", body="No")


def test_email_can_be_switched_off_site_wide(plain_user):
    """The site switch disables every outgoing message."""
    site = SiteConfig.get_solo()
    site.email_enabled = False
    site.save(update_fields=["email_enabled"])

    assert email_available() is False
    with pytest.raises(EmailUnavailable):
        send_email_confirmation(
            user=plain_user,
            new_email="alice@example.com",
            confirm_url="http://testserver/confirm-email/",
        )
