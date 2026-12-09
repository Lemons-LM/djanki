"""Tests for transactional soft deletion and its credential purge."""

from typing import cast

import pytest
from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import Client, RequestFactory

from apps.user.admin import WikiUserAdmin
from apps.user.exceptions import InvalidUserRights
from apps.user.models import UserSession, WikiUser
from apps.user.services.accounts import soft_delete_user
from apps.user.services.credentials import create_bot_credential
from apps.user.services.tokens import create_api_token
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def test_soft_delete_revokes_everything(user, plain_user):
    """Deletion revokes sessions, API tokens and bot credentials atomically."""
    plain_user.user_permissions.add(
        Permission.objects.get(content_type__app_label="user", codename="bot")
    )
    client = Client()
    client.force_login(plain_user)
    client.get("/preferences/")
    token, _ = create_api_token(user=plain_user, label="cli", days=30, actor=plain_user)
    credential, _ = create_bot_credential(user=plain_user, actor=plain_user, name="bot")

    soft_delete_user(user=plain_user, actor=user, reason="spam")
    soft_delete_user(user=plain_user, actor=user, reason="spam")  # idempotent

    plain_user.refresh_from_db()
    token.refresh_from_db()
    credential.refresh_from_db()
    assert plain_user.is_deleted
    assert token.revoked_at is not None
    assert credential.revoked_at is not None
    assert not UserSession.objects.filter(user=plain_user, revoked_at__isnull=True).exists()


def test_soft_delete_rejects_self():
    """An administrator cannot delete their own account through the service."""
    admin = make_user(superuser=True)
    with pytest.raises(InvalidUserRights):
        soft_delete_user(user=admin, actor=admin)


def test_admin_action_soft_deletes(plain_user, monkeypatch):
    """The Django admin action delegates to the service.

    The project does not mount the admin URLconf, so the action is invoked
    directly with a stub actor and message sink.
    """
    model_admin = cast(WikiUserAdmin, admin.site._registry[WikiUser])
    actor = make_user(superuser=True)
    request = RequestFactory().post("/admin/")
    request.user = actor
    monkeypatch.setattr(model_admin, "message_user", lambda *args, **kwargs: None)

    model_admin.soft_delete_selected(
        request,
        WikiUser.objects.filter(pk=plain_user.pk),
    )

    plain_user.refresh_from_db()
    assert plain_user.is_deleted


def test_admin_cannot_edit_is_deleted_directly():
    """The admin must use the soft-delete action, not the raw flag."""
    assert "is_deleted" in WikiUserAdmin.readonly_fields
