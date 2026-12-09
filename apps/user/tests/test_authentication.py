"""Tests for bot-password and OAuth2 token authentication."""

import json
from datetime import timedelta

import pytest
from django.contrib.auth import authenticate
from django.contrib.auth.models import Permission
from django.test import override_settings
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.user.authentication import (
    ApiTokenAuthentication,
    BotPasswordAuthentication,
    OAuth2IntrospectionAuthentication,
)
from apps.user.backends import WikiUserBackend
from apps.user.models import ApiToken
from apps.user.services.credentials import create_bot_credential, revoke_bot_credential

pytestmark = pytest.mark.django_db


def _request_with_authorization(value):
    """Create a DRF request with the supplied authorization header."""
    request = APIRequestFactory().get("/", HTTP_AUTHORIZATION=value, REMOTE_ADDR="192.0.2.8")
    return Request(request)


def test_bot_password_is_hashed_and_revocable(user, plain_user):
    """A bot secret authenticates once provisioned and fails after revocation."""
    permission = Permission.objects.get(content_type__app_label="user", codename="bot")
    plain_user.user_permissions.add(permission)
    credential, secret = create_bot_credential(
        user=plain_user,
        actor=user,
        name="nightly import",
    )
    assert credential.password_hash != secret
    assert credential.check_secret(secret)

    header = f"Bot {credential.credential_id}:{secret}"
    authenticated = BotPasswordAuthentication().authenticate(_request_with_authorization(header))
    assert authenticated is not None
    assert authenticated[0].pk == plain_user.pk

    revoke_bot_credential(credential_id=credential.credential_id, actor=user)
    with pytest.raises(AuthenticationFailed):
        BotPasswordAuthentication().authenticate(_request_with_authorization(header))


def test_bot_password_rejects_invalid_secret(user, plain_user):
    """Credential ids alone never authenticate a bot."""
    permission = Permission.objects.get(content_type__app_label="user", codename="bot")
    plain_user.user_permissions.add(permission)
    credential, _ = create_bot_credential(user=plain_user, actor=user, name="batch")

    with pytest.raises(AuthenticationFailed):
        BotPasswordAuthentication().authenticate(
            _request_with_authorization(f"Bot {credential.credential_id}:wrong-secret")
        )


def test_oauth2_introspection_maps_only_active_existing_users(user, monkeypatch):
    """OAuth bearer tokens require an active introspection response and local user."""

    class FakeResponse:
        """Minimal context-managed OAuth provider response."""

        def __enter__(self):
            """Return this response as a context manager."""
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            """Close the fake response context."""
            return False

        def read(self, size):
            """Return a bounded active-token response."""
            return json.dumps({"active": True, "username": user.username}).encode()

    def fake_open(request, timeout):
        """Return the deterministic fake introspection response."""
        assert request.full_url == "https://identity.example/introspect"
        assert timeout == 5
        return FakeResponse()

    class FakeOpener:
        """Return the deterministic response without contacting a provider."""

        def open(self, request, timeout):
            """Open a synthetic introspection response."""
            return fake_open(request, timeout)

    def fake_build_opener(handler):
        """Return a fake opener while keeping redirect policy under test control."""
        return FakeOpener()

    monkeypatch.setattr("apps.user.authentication.build_opener", fake_build_opener)
    with override_settings(
        OAUTH2_INTROSPECTION_URL="https://identity.example/introspect",
        OAUTH2_CLIENT_ID="wiki",
        OAUTH2_CLIENT_SECRET="provider-secret",
    ):
        result = OAuth2IntrospectionAuthentication().authenticate(
            _request_with_authorization("Bearer access-token")
        )

    assert result is not None
    assert result[0].pk == user.pk


def test_bot_credential_api_issues_secret_once_and_revokes(api_client, user, plain_user):
    """The management API exposes a generated secret only on creation."""
    permission = Permission.objects.get(content_type__app_label="user", codename="bot")
    plain_user.user_permissions.add(permission)
    response = api_client.post(
        "/api/v1/bot-credentials/",
        {"user_id": plain_user.pk, "name": "crawler"},
    )

    assert response.status_code == 201
    assert response.data["secret"]
    credential_id = response.data["credential_id"]
    revoke_response = api_client.delete(f"/api/v1/bot-credentials/{credential_id}/")

    assert revoke_response.status_code == 204


def test_soft_deleted_account_cannot_authenticate_or_restore_a_session(plain_user):
    """``is_deleted`` disables login and invalidates the stored backend lookup."""
    assert authenticate(username=plain_user.username, password="factory-password") is not None

    plain_user.is_deleted = True
    plain_user.save(update_fields=["is_deleted"])

    assert authenticate(username=plain_user.username, password="factory-password") is None
    assert WikiUserBackend().get_user(str(plain_user.pk)) is None


def test_soft_deleted_user_token_is_rejected(plain_user):
    """An API token stops working as soon as the account is soft-deleted."""
    token = ApiToken.objects.create(
        key="a1" * 32,
        user=plain_user,
        label="cli",
        expires_at=timezone.now() + timedelta(days=1),
    )
    authentication = ApiTokenAuthentication()
    header = f"Token {token.key}"
    assert authentication.authenticate(_request_with_authorization(header)) is not None

    plain_user.is_deleted = True
    plain_user.save(update_fields=["is_deleted"])

    with pytest.raises(AuthenticationFailed):
        authentication.authenticate(_request_with_authorization(header))


def test_soft_deleted_session_is_discarded(client, plain_user):
    """A session created before deletion no longer authenticates the request."""
    client.force_login(plain_user)
    plain_user.is_deleted = True
    plain_user.save(update_fields=["is_deleted"])

    response = client.get("/")

    assert response.wsgi_request.user.is_authenticated is False
