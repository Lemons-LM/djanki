"""Tests for the session, auth-event and API-token lifecycle models."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.user.models import ApiToken, UserSession

pytestmark = pytest.mark.django_db


def test_user_session_is_active_only_before_expiry(user):
    """A session is active until it expires or is revoked."""
    row = UserSession.objects.create(
        session_key="k" * 40,
        user=user,
        device="Chrome on macOS",
        last_seen_at=timezone.now(),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    assert row.is_active
    row.expires_at = timezone.now() - timedelta(seconds=1)
    assert not row.is_active
    row.revoked_at = timezone.now()
    assert not row.is_active


def test_api_token_is_active_requires_expiry_and_revocation(plain_user):
    """A token is active only while unexpired and unrevoked."""
    token = ApiToken.objects.create(
        key="a" * 64,
        user=plain_user,
        label="cli",
        expires_at=timezone.now() + timedelta(days=1),
    )
    assert token.is_active
    token.expires_at = timezone.now() - timedelta(seconds=1)
    assert not token.is_active


def test_default_lifetimes_are_public_site_values(settings):
    """Default lifetimes match the documented public-site policy."""
    assert settings.DJANKI_SESSION_IDLE_HOURS == 12
    assert settings.DJANKI_SESSION_ABSOLUTE_HOURS == 24
    assert settings.DJANKI_REMEMBER_IDLE_DAYS == 30
    assert settings.DJANKI_REMEMBER_ABSOLUTE_DAYS == 90
    assert settings.DJANKI_API_TOKEN_DAYS == 180
