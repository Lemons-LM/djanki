"""Tests for the token and bot-password preferences section."""

import pytest
from django.contrib.auth.models import Permission

from apps.user.models import BotCredential

pytestmark = pytest.mark.django_db


def test_create_token_shows_secret_once(client, user):
    """A created token's key is shown on the POST response and never again."""
    client.force_login(user)
    response = client.post(
        "/preferences/",
        {"section": "tokens", "action": "create_token", "label": "cli", "days": "30"},
    )
    assert response.status_code == 200
    assert response.context["issued_token"]
    listing = client.get("/preferences/?section=tokens")
    assert listing.context["issued_token"] is None
    assert all("key" not in row for row in listing.context["api_tokens"])


def test_bot_self_service_requires_bot_permission(client, plain_user):
    """Self-service bot passwords still require the bot right."""
    client.force_login(plain_user)
    response = client.post(
        "/preferences/",
        {"section": "tokens", "action": "create_bot", "name": "nightly", "days": "30"},
    )
    assert response.status_code == 200
    assert BotCredential.objects.filter(user=plain_user).count() == 0


def test_bot_self_service_allows_bot_user(client, user):
    """A bot-right holder can issue their own bot password."""
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="user", codename="bot")
    )
    client.force_login(user)
    response = client.post(
        "/preferences/",
        {"section": "tokens", "action": "create_bot", "name": "nightly", "days": "30"},
    )
    assert response.status_code == 200
    assert response.context["issued_bot_secret"]
