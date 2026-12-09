"""Tests for session and token revocation on credential changes."""

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.test import Client
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.user.models import UserSession
from apps.user.services.tokens import create_api_token

pytestmark = pytest.mark.django_db


def test_password_change_keeps_current_and_revokes_other_sessions(client, user):
    """Changing the password re-keys the caller and signs out other devices."""
    other = Client()
    other.force_login(user)
    other.get("/preferences/")
    client.force_login(user)
    client.get("/preferences/")
    current_key = client.session.session_key

    response = client.post(
        "/preferences/",
        {
            "section": "password",
            "current_password": "factory-password",
            "new_password": "new-password-123",
            "confirm_password": "new-password-123",
        },
    )
    assert response.status_code == 302
    assert client.session.session_key != current_key
    assert UserSession.objects.filter(user=user, revoked_at__isnull=False).exists()
    other.get("/preferences/")
    assert other.session.get("_auth_user_id") is None


def test_password_reset_revokes_all_sessions_and_tokens(client, user):
    """A reset signs out every device and revokes first-party API tokens."""
    token, _ = create_api_token(user=user, label="cli", days=30, actor=user)
    client.force_login(user)
    client.get("/preferences/")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    reset = default_token_generator.make_token(user)

    response = client.post(
        f"/password-reset/{uid}/{reset}/",
        {"new_password": "new-password-123", "confirm_password": "new-password-123"},
    )
    assert response.status_code == 302
    token.refresh_from_db()
    assert token.revoked_at is not None
    assert not UserSession.objects.filter(user=user, revoked_at__isnull=True).exists()
