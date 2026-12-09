"""Tests for expiry- and revocation-aware API token authentication."""

import importlib
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps
from django.db import connection
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.user.authentication import ApiTokenAuthentication
from apps.user.models import ApiToken

pytestmark = pytest.mark.django_db


def _request_with_authorization(value):
    """Create a DRF request carrying the supplied authorization header."""
    request = APIRequestFactory().get("/", HTTP_AUTHORIZATION=value, REMOTE_ADDR="192.0.2.8")
    return Request(request)


def test_expired_token_is_rejected(plain_user):
    """A token past its expiry never authenticates."""
    token = ApiToken.objects.create(
        key="b" * 64,
        user=plain_user,
        label="cli",
        expires_at=timezone.now() - timedelta(seconds=1),
    )
    with pytest.raises(AuthenticationFailed):
        ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {token.key}"))


def test_revoked_and_deleted_user_tokens_are_rejected(plain_user):
    """Revoked tokens and tokens owned by deleted accounts are rejected."""
    revoked = ApiToken.objects.create(
        key="c" * 64,
        user=plain_user,
        label="cli",
        expires_at=timezone.now() + timedelta(days=1),
        revoked_at=timezone.now(),
    )
    with pytest.raises(AuthenticationFailed):
        ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {revoked.key}"))
    plain_user.is_deleted = True
    plain_user.save(update_fields=["is_deleted"])
    live = ApiToken.objects.create(
        key="f" * 64,
        user=plain_user,
        label="cli",
        expires_at=timezone.now() + timedelta(days=1),
    )
    with pytest.raises(AuthenticationFailed):
        ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {live.key}"))


def test_valid_token_updates_last_used_at_most_once_per_minute(plain_user):
    """Successful authentication timestamps use, but at most once per minute."""
    token = ApiToken.objects.create(
        key="d" * 64,
        user=plain_user,
        label="cli",
        expires_at=timezone.now() + timedelta(days=1),
    )
    ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {token.key}"))
    token.refresh_from_db()
    first = token.last_used_at
    assert first is not None
    ApiTokenAuthentication().authenticate(_request_with_authorization(f"Token {token.key}"))
    token.refresh_from_db()
    assert token.last_used_at == first


def test_migration_copies_legacy_rows(transactional_db, plain_user):
    """The data migration copies rows from the legacy authtoken table."""
    with connection.cursor() as cursor:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS authtoken_token "
            "(key varchar(40) PRIMARY KEY, user_id bigint NOT NULL)"
        )
        cursor.execute(
            "INSERT INTO authtoken_token (key, user_id) VALUES (%s, %s)",
            ["e" * 40, plain_user.pk],
        )
    module = importlib.import_module("apps.user.migrations.0010_tokens_from_authtoken")
    module.copy_legacy_tokens(django_apps, SimpleNamespace(connection=connection))
    assert ApiToken.objects.filter(key="e" * 40, user=plain_user).exists()
