"""Tests for the active-sessions preferences page."""

import pytest
from django.test import Client

from apps.user.models import UserSession

pytestmark = pytest.mark.django_db


def test_sessions_page_lists_only_my_devices(client, user, plain_user):
    """The device list is scoped to the signed-in account."""
    client.force_login(user)
    client.get("/preferences/")
    other = Client()
    other.force_login(plain_user)
    other.get("/preferences/")

    response = client.get("/preferences/?section=sessions")
    content = response.content.decode()
    assert plain_user.username not in content
    assert response.context["active_sessions"]


def test_revoke_other_session_keeps_current(client, user):
    """Revoking another device leaves the caller signed in."""
    other = Client()
    other.force_login(user)
    other.get("/preferences/")
    client.force_login(user)
    client.get("/preferences/")
    row = UserSession.objects.exclude(session_key=client.session.session_key).get(user=user)

    client.post(
        "/preferences/",
        {"section": "sessions", "action": "revoke", "session_id": row.pk},
    )
    assert UserSession.objects.get(pk=row.pk).revoked_at is not None
    client.get("/preferences/")
    assert client.session.get("_auth_user_id") == str(user.pk)


def test_revoke_others_removes_all_but_current(client, user):
    """Signing out everywhere keeps only the current row active."""
    other = Client()
    other.force_login(user)
    other.get("/preferences/")
    client.force_login(user)
    client.get("/preferences/")
    current = client.session.session_key

    client.post("/preferences/", {"section": "sessions", "action": "revoke_others"})

    rows = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    assert rows.count() == 1
    assert rows.get().session_key == current
