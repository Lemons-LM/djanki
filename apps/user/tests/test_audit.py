"""Tests for the private auth audit store and throttling helpers."""

from datetime import timedelta

import pytest
from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone

from apps.special.models import OperationLog
from apps.user.models import AuthEvent
from apps.user.services.audit import (
    EVENT_LOGIN,
    EVENT_LOGIN_FAILED,
    EVENT_PASSWORD_RESET_REQUESTED,
    auth_event_count,
    is_login_throttled,
    is_password_reset_throttled,
    record_auth_event,
)

pytestmark = pytest.mark.django_db


def test_record_auth_event_hashes_identifier_and_keeps_metadata(user):
    """Identifiers are stored only as a lowercase SHA-256 digest plus metadata."""
    event = record_auth_event(
        event=EVENT_LOGIN,
        user=user,
        identifier="Alice",
        ip_address="192.0.2.10",
        user_agent="UA",
        device="Chrome on macOS",
        details={"remember": True},
    )
    assert len(event.identifier_hash) == 64
    assert event.identifier_hash == event.identifier_hash.lower()
    assert event.username == "Alice"
    assert event.details == {"remember": True}
    assert event.ip_address == "192.0.2.10"
    assert event.user_agent == "UA"
    assert event.device == "Chrome on macOS"


def test_record_auth_event_stores_empty_hash_for_missing_identifier(user):
    """Events without an identifier store an empty hash instead of hashing ``""``."""
    event = record_auth_event(event=EVENT_LOGIN, user=user, username="alice")
    assert event.identifier_hash == ""
    assert event.username == "alice"
    assert event.details == {}


def test_login_throttle_counts_only_the_window():
    """Only failures for the same identifier inside the window trigger throttling."""
    for _ in range(settings.DJANKI_LOGIN_FAILURE_LIMIT):
        record_auth_event(event=EVENT_LOGIN_FAILED, identifier="bob", ip_address="192.0.2.1")
    assert is_login_throttled("bob")
    assert not is_login_throttled("alice")


def test_login_throttle_ignores_failures_outside_the_window():
    """Failures older than the configured window do not count."""
    now = timezone.now()
    for _ in range(settings.DJANKI_LOGIN_FAILURE_LIMIT):
        record_auth_event(event=EVENT_LOGIN_FAILED, identifier="carol")
    # The events were written "now"; evaluate the throttle in the future instead
    # of back-dating rows (created_at is auto_now_add).
    future = now + timedelta(minutes=settings.DJANKI_LOGIN_FAILURE_WINDOW_MINUTES, seconds=2)
    assert is_login_throttled("carol", now=now)
    assert not is_login_throttled("carol", now=future)


def test_password_reset_throttle_uses_accepted_requests():
    """Every accepted reset request counts against the hourly identifier limit."""
    for _ in range(settings.DJANKI_PASSWORD_RESET_HOURLY_LIMIT):
        record_auth_event(event=EVENT_PASSWORD_RESET_REQUESTED, identifier="a@example.com")
    assert is_password_reset_throttled("a@example.com")
    assert not is_password_reset_throttled("b@example.com")


def test_auth_event_count_filters_by_event_identifier_and_since():
    """Counts are scoped to one event, one identifier hash and the time window."""
    record_auth_event(event=EVENT_LOGIN_FAILED, identifier="dave")
    record_auth_event(event=EVENT_LOGIN_FAILED, identifier="erin")
    record_auth_event(event=EVENT_LOGIN, identifier="dave")
    since = timezone.now() - timedelta(minutes=1)
    assert auth_event_count(event=EVENT_LOGIN_FAILED, identifier="dave", since=since) == 1
    assert auth_event_count(event=EVENT_LOGIN_FAILED, identifier="nobody", since=since) == 0


def test_auth_events_never_enter_the_public_operation_log():
    """Auth audit rows stay private; nothing is mirrored into ``OperationLog``."""
    record_auth_event(event=EVENT_LOGIN_FAILED, identifier="bob", ip_address="192.0.2.1")
    assert not OperationLog.objects.filter(event__startswith="auth.").exists()


def test_identifier_buckets_are_casefolded(settings):
    """``Bob`` and ``bob`` count against the same throttle bucket."""
    settings.DJANKI_LOGIN_FAILURE_LIMIT = 1
    record_auth_event(event=EVENT_LOGIN_FAILED, identifier="Bob")
    assert is_login_throttled("bob")


def test_record_auth_event_truncates_oversized_metadata():
    """Oversized metadata is truncated to the model limits instead of failing."""
    event = record_auth_event(
        event=EVENT_LOGIN_FAILED,
        identifier="x" * 200,
        user_agent="u" * 600,
        device="d" * 200,
    )
    assert len(event.username) == 150
    assert len(event.user_agent) == 512
    assert len(event.device) == 120


def test_record_auth_event_never_raises_and_keeps_transaction_usable(monkeypatch):
    """A failing audit save is rolled back to a savepoint and never escapes."""

    def failing_save(self, *args, **kwargs):
        raise DatabaseError("audit store unavailable")

    monkeypatch.setattr(AuthEvent, "save", failing_save)
    event = record_auth_event(event=EVENT_LOGIN_FAILED, identifier="bob")
    assert event.pk is None
    # The surrounding transaction is still usable: this query must not fail.
    assert AuthEvent.objects.count() == 0
