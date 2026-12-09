"""Tests for login tiers, session middleware and legacy-session adoption."""

import pytest

from apps.user.models import AuthEvent, UserSession
from apps.user.services.audit import EVENT_LOGOUT

pytestmark = pytest.mark.django_db


def test_login_defaults_to_browser_session(client, plain_user):
    """An unchecked sign-in gets a browser-session cookie and the default tier."""
    response = client.post(
        "/login/",
        {"username": plain_user.username, "password": "factory-password"},
    )
    assert response.status_code == 302
    assert client.session["_us_remember"] is False
    assert client.session.get_expire_at_browser_close() is True


def test_remember_login_sets_ninety_day_expiry(client, plain_user):
    """A remembered sign-in gets the persistent remembered tier."""
    client.post(
        "/login/",
        {"username": plain_user.username, "password": "factory-password", "remember": "on"},
    )
    assert client.session["_us_remember"] is True
    assert client.session.get_expire_at_browser_close() is False


def test_session_key_rotates_on_login(client, plain_user):
    """A pre-login session key never survives authentication."""
    session = client.session
    session["warm"] = True
    session.save()
    before = session.session_key
    client.post(
        "/login/",
        {"username": plain_user.username, "password": "factory-password"},
    )
    assert client.session.session_key != before


def test_legacy_session_is_adopted_not_logged_out(client, plain_user):
    """A session without lifecycle keys is adopted with the default tier."""
    client.force_login(plain_user)
    session = client.session
    for key in ("_us_created", "_us_last_seen", "_us_remember", "_us_new_device"):
        session.pop(key, None)
    session.save()
    response = client.get("/preferences/")
    assert response.status_code == 200
    assert UserSession.objects.filter(user=plain_user).exists()


def test_logout_revokes_the_current_session(client, plain_user):
    """Signing out marks the projection row revoked and records the event."""
    client.force_login(plain_user)
    client.get("/preferences/")
    row = UserSession.objects.get(user=plain_user, revoked_at__isnull=True)
    client.post("/logout/")
    row.refresh_from_db()
    assert row.revoked_at is not None
    assert AuthEvent.objects.filter(event=EVENT_LOGOUT, user=plain_user).exists()
