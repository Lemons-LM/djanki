"""Tests for sign-in and password-reset throttling."""

import pytest

from apps.user.models import AuthEvent
from apps.user.services.audit import (
    EVENT_LOGIN_THROTTLED,
    EVENT_PASSWORD_RESET_REQUESTED,
    EVENT_PASSWORD_RESET_THROTTLED,
)

pytestmark = pytest.mark.django_db


def test_login_is_throttled_after_limit(client, plain_user, settings):
    """At the failure limit, even correct credentials are refused generically."""
    settings.DJANKI_LOGIN_FAILURE_LIMIT = 2
    for _ in range(2):
        client.post("/login/", {"username": plain_user.username, "password": "wrong"})
    response = client.post(
        "/login/",
        {"username": plain_user.username, "password": "factory-password"},
    )
    assert response.status_code == 200
    assert b"Too many" in response.content
    assert AuthEvent.objects.filter(event=EVENT_LOGIN_THROTTLED).exists()


def test_unknown_reset_identifier_is_recorded_and_indistinguishable(client, mailoutbox):
    """Unknown identifiers get the same page and produce no mail."""
    response = client.post("/password-reset/", {"identifier": "ghost@example.com"})
    known = client.post("/password-reset/", {"identifier": "no-such-user-either"})
    marker = b"If that account has an email address"
    assert response.status_code == known.status_code == 200
    assert marker in response.content
    assert marker in known.content
    assert b"ghost@example.com" not in response.content
    assert not mailoutbox
    assert AuthEvent.objects.filter(event=EVENT_PASSWORD_RESET_REQUESTED).count() == 2


def test_reset_limit_skips_sending(client, user, settings, mailoutbox):
    """Above the hourly limit the request still succeeds without sending mail."""
    user.email = "user@example.com"
    user.save(update_fields=["email"])
    settings.DJANKI_PASSWORD_RESET_HOURLY_LIMIT = 1
    client.post("/password-reset/", {"identifier": user.email})
    client.post("/password-reset/", {"identifier": user.email})
    assert len(mailoutbox) == 1
    assert AuthEvent.objects.filter(event=EVENT_PASSWORD_RESET_THROTTLED).exists()
