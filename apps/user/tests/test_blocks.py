"""Tests for blocks and unblocks."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client
from django.utils import timezone

from apps.core.exceptions import PermissionDenied
from apps.user.exceptions import InvalidBlock
from apps.user.models import Block, UserSession
from apps.user.services.blocks import block_user, unblock_user

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def target():
    """Return a normal user to block."""
    return User.objects.create_user(username="target", password="test-password")


def test_block_then_unblock(user, target):
    """Blocking is visible immediately; unblocking lifts all active blocks."""
    block = block_user(target=target, blocked_by=user, reason="vandalism")

    assert block.is_active is True
    assert target.is_currently_blocked is True

    assert unblock_user(target=target, unblocked_by=user, reason="appeal") == 1
    block.refresh_from_db()
    assert block.unblocked_at is not None
    assert target.is_currently_blocked is False


def test_autoblock_creates_soft_ip_block_and_lifts_it_with_user_block(user, target):
    """Autoblock derives a linked edit-only IP block from the user's latest IP."""
    target.last_used_ip = "203.0.113.42"
    target.save(update_fields=["last_used_ip"])

    block = block_user(target=target, blocked_by=user, autoblock=True, reason="abuse")
    derived = Block.objects.get(autoblock_source=block)

    assert derived.target_ip == "203.0.113.42"
    assert derived.autoblock is True
    assert derived.soft is True
    assert Block.active_blocks_for_ip("203.0.113.42") == [derived]
    assert unblock_user(target=target, unblocked_by=user) == 2
    derived.refresh_from_db()
    assert derived.unblocked_at is not None
    assert Block.active_blocks_for_ip("203.0.113.42") == []


def test_expired_block_is_inactive(user, target):
    """A block whose expiry is in the past does not apply."""
    now = timezone.now()
    block = Block.objects.create(
        target=target,
        blocked_by=user,
        start_at=now - timedelta(days=2),
        expires_at=now - timedelta(days=1),
    )
    assert block.is_expired is True
    assert block.is_active is False
    assert target.is_currently_blocked is False


def test_block_rejects_past_expiry(user, target):
    """A block cannot be created already expired."""
    with pytest.raises(InvalidBlock):
        block_user(
            target=target,
            blocked_by=user,
            expires_at=timezone.now() - timedelta(seconds=1),
        )


def test_block_rejects_self(user):
    """Users cannot block themselves."""
    with pytest.raises(InvalidBlock):
        block_user(target=user, blocked_by=user)


def test_block_requires_permission(user, target):
    """A normal user without block rights cannot block."""
    editor = User.objects.create_user(username="editor", password="test-password")
    editor.groups.add(Group.objects.get(name="user"))

    with pytest.raises(PermissionDenied):
        block_user(target=target, blocked_by=editor, reason="nope")


def test_block_can_revoke_sessions(user, plain_user):
    """Blocking with revoke_sessions signs the target out on every device."""
    client = Client()
    client.force_login(plain_user)
    client.get("/preferences/")
    assert UserSession.objects.filter(user=plain_user, revoked_at__isnull=True).exists()

    block_user(target=plain_user, blocked_by=user, revoke_sessions=True)

    assert not UserSession.objects.filter(user=plain_user, revoked_at__isnull=True).exists()
