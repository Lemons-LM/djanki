"""Tests for device labels and the session lifecycle services."""

from datetime import timedelta

import pytest
from django.contrib.auth import login
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.test import RequestFactory
from django.utils import timezone

from apps.user.models import UserSession
from apps.user.services.sessions import (
    begin_session,
    describe_device,
    enforce_session_lifecycle,
    on_password_changed,
    prune_sessions,
    revoke_session,
)
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def _request_for(user):
    """Build a request with a real database-backed session for ``user``."""
    request = RequestFactory().get("/")
    request.session = SessionStore()
    request.session.create()
    request.user = user
    return request


def test_describe_device_labels_common_clients():
    """Known browser/OS pairs produce stable labels, and unknown agents fall back."""
    assert (
        describe_device(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        == "Chrome on macOS"
    )
    assert (
        describe_device(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"
        )
        == "Firefox on Windows"
    )
    assert (
        describe_device(
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
        )
        == "Safari on iOS"
    )
    assert describe_device("curl/8.7") == "Unknown device"


def test_begin_session_writes_tier_and_row(plain_user):
    """A remembered login stores the persistent tier and its projection row."""
    request = _request_for(plain_user)
    row = begin_session(request, remember=True)
    assert request.session["_us_remember"] is True
    assert row.session_key == request.session.session_key
    assert row.expires_at > timezone.now() + timedelta(days=89)


def test_idle_expiry_logs_out(plain_user):
    """A session idle past the tier limit is logged out and marked expired."""
    request = _request_for(plain_user)
    begin_session(request, remember=False)
    request.session["_us_last_seen"] = (timezone.now() - timedelta(hours=13)).isoformat()
    assert enforce_session_lifecycle(request) == "idle_timeout"
    assert not request.user.is_authenticated


def test_absolute_expiry_logs_out_even_with_recent_activity(plain_user):
    """The absolute lifetime wins even when the session was active recently."""
    request = _request_for(plain_user)
    begin_session(request, remember=True)
    request.session["_us_created"] = (timezone.now() - timedelta(days=91)).isoformat()
    assert enforce_session_lifecycle(request) == "expired"
    assert not request.user.is_authenticated


def test_revoke_session_deletes_django_session(plain_user):
    """Revoking a device removes the authoritative Django session row."""
    request = _request_for(plain_user)
    row = begin_session(request, remember=False)
    revoke_session(row, actor=plain_user, reason="user_requested")
    assert not Session.objects.filter(session_key=row.session_key).exists()
    row.refresh_from_db()
    assert row.revoked_at is not None


def test_password_change_keeps_current_device_and_rekeys(plain_user):
    """Password changes keep the caller signed in on a rotated session key."""
    request = _request_for(plain_user)
    login(request, plain_user)
    row = begin_session(request, remember=False)
    old_key = request.session.session_key
    on_password_changed(request, plain_user)
    row.refresh_from_db()
    assert row.session_key == request.session.session_key != old_key
    assert row.revoked_at is None


def test_touch_writes_at_most_once_per_interval(plain_user):
    """Activity inside the touch interval does not rewrite the projection."""
    request = _request_for(plain_user)
    row = begin_session(request, remember=False)
    row.last_seen_at = timezone.now() - timedelta(hours=1)
    row.save(update_fields=["last_seen_at"])
    request.session["_us_last_seen"] = (timezone.now() - timedelta(minutes=1)).isoformat()
    assert enforce_session_lifecycle(request) is None
    row.refresh_from_db()
    assert row.last_seen_at < timezone.now() - timedelta(minutes=30)


def test_device_limit_evicts_least_recent_and_keeps_current(plain_user, settings):
    """When the cap is exceeded the least-recently-used other device is revoked."""
    settings.DJANKI_MAX_SESSIONS_PER_USER = 2
    first = _request_for(plain_user)
    first_row = begin_session(first, remember=False)
    first_row.last_seen_at = timezone.now() - timedelta(hours=2)
    first_row.save(update_fields=["last_seen_at"])
    second = _request_for(plain_user)
    begin_session(second, remember=False)
    third = _request_for(plain_user)
    current = begin_session(third, remember=False)
    assert UserSession.objects.filter(user=plain_user, revoked_at__isnull=True).count() == 2
    first_row.refresh_from_db()
    assert first_row.revoked_at is not None
    assert UserSession.objects.get(pk=current.pk).revoked_at is None


def test_prune_removes_old_rows(plain_user):
    """Rows expired or revoked before the cutoff are deleted."""
    old = UserSession.objects.create(
        session_key="o" * 40,
        user=plain_user,
        device="x",
        last_seen_at=timezone.now() - timedelta(days=60),
        expires_at=timezone.now() - timedelta(days=40),
    )
    prune_sessions(timezone.now() - timedelta(days=30))
    assert not UserSession.objects.filter(pk=old.pk).exists()


def test_adopted_legacy_session_is_not_logged_out():
    """A session without lifecycle keys is adopted with the default tier."""
    user = make_user(username="legacy-user")
    request = _request_for(user)
    row = enforce_session_lifecycle(request)
    assert row is None
    assert request.user.is_authenticated
    assert UserSession.objects.filter(user=user, session_key=request.session.session_key).exists()
