"""Tests for autoconfirmed promotion and no-create registration blocks."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone

from apps.core.models.site import SiteConfig
from apps.core.services.pages import create_page
from apps.user.exceptions import InvalidRegistration
from apps.user.models import Block
from apps.user.services.accounts import register_user
from apps.user.services.autoconfirm import maybe_autoconfirm

pytestmark = pytest.mark.django_db
User = get_user_model()


def _set_thresholds(age_days: int, edits: int) -> None:
    """Configure the site's promotion thresholds."""
    site = SiteConfig.get_solo()
    site.autoconfirm_age_days = age_days
    site.autoconfirm_edit_count = edits
    site.save(update_fields=["autoconfirm_age_days", "autoconfirm_edit_count"])


def test_promotion_requires_both_age_and_edit_count(plain_user):
    """Either threshold alone is insufficient."""
    _set_thresholds(4, 1)
    plain_user.groups.add(Group.objects.get(name="user"))
    create_page(title="Edit One", main_content="x", author=plain_user)

    assert maybe_autoconfirm(plain_user) is False
    plain_user.date_joined = timezone.now() - timedelta(days=5)
    plain_user.save(update_fields=["date_joined"])

    assert maybe_autoconfirm(plain_user) is True
    assert plain_user.groups.filter(name="autoconfirmed").exists()
    assert maybe_autoconfirm(plain_user) is False


def test_edit_hook_promotes_when_thresholds_are_met(plain_user):
    """A page edit triggers promotion through the registered hook."""
    _set_thresholds(0, 1)
    plain_user.groups.add(Group.objects.get(name="user"))

    create_page(title="Hook Page", main_content="x", author=plain_user)

    assert plain_user.groups.filter(name="autoconfirmed").exists()


def test_registration_rejects_no_create_ip_block(user):
    """A no-create block prevents account creation from that address."""
    Block.objects.create(
        target_ip="203.0.113.9",
        blocked_by=user,
        no_create=True,
    )

    with pytest.raises(InvalidRegistration):
        register_user(username="newcomer", password="long-enough-password", ip="203.0.113.9")

    assert not User.objects.filter(username="newcomer").exists()
