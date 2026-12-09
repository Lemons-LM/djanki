"""Tests for the new-device sign-in notification."""

import pytest
from django.test import Client
from django.utils import timezone

from apps.user.models import UserPreferences

pytestmark = pytest.mark.django_db


def _confirmed_email(user):
    """Give ``user`` a confirmed address that accepts wiki email."""
    user.email = "user@example.com"
    user.email_confirmed_at = timezone.now()
    user.save(update_fields=["email", "email_confirmed_at"])
    UserPreferences.objects.update_or_create(user=user, defaults={"email_allow": True})


def test_new_device_sends_one_email(client, user, mailoutbox):
    """The first sign-in from a device sends exactly one notice."""
    _confirmed_email(user)
    client.post(
        "/login/",
        {"username": user.username, "password": "factory-password"},
    )
    assert len(mailoutbox) == 1
    assert "new sign-in" in mailoutbox[0].subject.lower()


def test_known_device_does_not_notify(user, mailoutbox):
    """A repeat sign-in from the same device and address stays quiet."""
    _confirmed_email(user)
    first = Client()
    first.post("/login/", {"username": user.username, "password": "factory-password"})
    second = Client()
    second.post("/login/", {"username": user.username, "password": "factory-password"})
    assert len(mailoutbox) == 1


def test_email_failure_does_not_block_login(client, user, monkeypatch):
    """A broken mail backend never prevents sign-in."""
    _confirmed_email(user)
    monkeypatch.setattr("apps.user.services.email.send_mail", lambda **kwargs: 1 / 0)
    response = client.post(
        "/login/",
        {"username": user.username, "password": "factory-password"},
    )
    assert response.status_code == 302
