"""Tests for API token provisioning, revocation and rotation."""

import pytest

from apps.core.exceptions import ContentValidationError, PermissionDenied
from apps.user.models import AuthEvent
from apps.user.services.audit import EVENT_TOKEN_REVOKED
from apps.user.services.tokens import (
    create_api_token,
    revoke_api_token,
    rotate_api_token,
)
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def test_create_and_revoke_token(plain_user):
    """Creating returns a one-time secret and revoking disables the token."""
    token, key = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    assert len(key) == 64
    assert token.is_active
    revoke_api_token(token, actor=plain_user)
    token.refresh_from_db()
    assert not token.is_active
    assert AuthEvent.objects.filter(event=EVENT_TOKEN_REVOKED, user=plain_user).exists()


def test_token_expiry_is_capped(plain_user):
    """A requested lifetime above the configured maximum is rejected."""
    with pytest.raises(ContentValidationError):
        create_api_token(user=plain_user, label="cli", days=999, actor=plain_user)


def test_rotate_revokes_old_and_returns_new(plain_user):
    """Rotation revokes the old secret and issues a replacement."""
    token, _ = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    new, key = rotate_api_token(token, days=30, actor=plain_user)
    token.refresh_from_db()
    assert token.revoked_at is not None
    assert new.key == key
    assert new.label == token.label


def test_cross_user_creation_requires_rights(plain_user):
    """Creating a token for another account needs the user-rights permission."""
    actor = make_user(username="token-actor")
    with pytest.raises(PermissionDenied):
        create_api_token(user=plain_user, label="cli", days=30, actor=actor)


def test_rotation_validation_failure_keeps_old_token_active(plain_user):
    """An invalid rotation request must not revoke the working token."""
    token, _ = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    with pytest.raises(ContentValidationError):
        rotate_api_token(token, days=999, actor=plain_user)
    token.refresh_from_db()
    assert token.revoked_at is None
    assert token.is_active
