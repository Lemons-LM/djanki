"""Session lifetime, device tracking and revocation services.

Django's session store stays authoritative: revoking a device deletes its
``django.contrib.sessions`` row. The :class:`UserSession` projection records the
device metadata and lets the owner list and revoke sessions.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import cast

from django.conf import settings
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.models import Session
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest
from django.utils import timezone

from apps.user.models import AuthEvent, UserSession, WikiUser
from apps.user.network import client_ip
from apps.user.services import audit

logger = logging.getLogger(__name__)

_TOUCH_SECONDS = 60
"""Fallback touch interval when the setting is missing."""


def describe_device(user_agent: str) -> str:
    """Return a short human label such as ``"Chrome on macOS"`` for a user agent."""
    browser = ""
    if "Edg/" in user_agent:
        browser = "Edge"
    elif "OPR/" in user_agent:
        browser = "Opera"
    elif "CriOS/" in user_agent:
        browser = "Chrome"
    elif "FxiOS/" in user_agent:
        browser = "Firefox"
    elif "Chrome/" in user_agent:
        browser = "Chrome"
    elif "Firefox/" in user_agent:
        browser = "Firefox"
    elif "Safari/" in user_agent:
        browser = "Safari"

    platform = ""
    if "iPhone" in user_agent or "iPad" in user_agent or "iPod" in user_agent:
        platform = "iOS"
    elif "Android" in user_agent:
        platform = "Android"
    elif "Windows" in user_agent:
        platform = "Windows"
    elif "Macintosh" in user_agent or "Mac OS X" in user_agent:
        platform = "macOS"
    elif "Linux" in user_agent:
        platform = "Linux"

    if browser and platform:
        return f"{browser} on {platform}"
    if browser or platform:
        return browser or platform
    return "Unknown device"


def session_lifetimes(remember: bool) -> tuple[timedelta, timedelta]:
    """Return ``(idle, absolute)`` lifetimes for the selected login tier."""
    if remember:
        return (
            timedelta(days=settings.DJANKI_REMEMBER_IDLE_DAYS),
            timedelta(days=settings.DJANKI_REMEMBER_ABSOLUTE_DAYS),
        )
    return (
        timedelta(hours=settings.DJANKI_SESSION_IDLE_HOURS),
        timedelta(hours=settings.DJANKI_SESSION_ABSOLUTE_HOURS),
    )


def _parse_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO timestamp stored in the session, returning ``None`` if invalid."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _request_device(request: HttpRequest) -> tuple[str, str | None, str]:
    """Return ``(device, ip, user_agent)`` for the request."""
    user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:512]
    return describe_device(user_agent), client_ip(request), user_agent


def begin_session(
    request: HttpRequest,
    *,
    remember: bool,
    notifications_url: str = "",
) -> UserSession:
    """Start tracking a just-authenticated session and persist its tier."""
    session_key = request.session.session_key
    if not getattr(request.user, "is_authenticated", False) or not session_key:
        raise ValueError("begin_session requires an authenticated request with a session")
    user = cast(WikiUser, request.user)

    now = timezone.now()
    _idle, absolute = session_lifetimes(remember)
    if remember:
        request.session.set_expiry(int(absolute.total_seconds()))
    else:
        request.session.set_expiry(0)

    device, ip, user_agent = _request_device(request)
    is_new_device = not AuthEvent.objects.filter(
        user=user,
        event=audit.EVENT_LOGIN,
        device=device,
        ip_address=ip,
        created_at__gte=now - timedelta(days=30),
    ).exists()

    request.session["_us_created"] = now.isoformat()
    request.session["_us_last_seen"] = now.isoformat()
    request.session["_us_remember"] = remember
    request.session.modified = True

    row = UserSession.objects.create(
        session_key=session_key,
        user=user,
        remember=remember,
        user_agent=user_agent,
        device=device,
        ip_address=ip,
        last_seen_at=now,
        expires_at=now + absolute,
    )
    enforce_device_limit(user, current_key=session_key)
    audit.record_auth_event(
        event=audit.EVENT_LOGIN,
        user=user,
        identifier=user.get_username(),
        ip_address=ip,
        user_agent=user_agent,
        device=device,
        details={"remember": remember, "session_id": row.pk, "new_device": is_new_device},
    )
    if is_new_device and notifications_url:
        _maybe_notify_new_device(user, device, ip, notifications_url)
    return row


def _maybe_notify_new_device(
    user: WikiUser,
    device: str,
    ip_address: str | None,
    sessions_url: str,
) -> None:
    """Send at most one new-device notice per user per hour."""
    if not settings.DJANKI_LOGIN_NOTIFY_NEW_DEVICE:
        return
    since = timezone.now() - timedelta(hours=1)
    if AuthEvent.objects.filter(
        user=user,
        event=audit.EVENT_NEW_DEVICE_NOTIFIED,
        created_at__gte=since,
    ).exists():
        return
    from apps.user.services.email import email_available, send_new_device_email

    if not email_available():
        return
    try:
        send_new_device_email(
            user=user,
            device=device,
            ip_address=ip_address,
            sessions_url=sessions_url,
        )
    except Exception:  # noqa: BLE001 - notification failures must not block login
        logger.exception("Failed to send new-device notification")
        return
    audit.record_auth_event(
        event=audit.EVENT_NEW_DEVICE_NOTIFIED,
        user=user,
        identifier=user.get_username(),
        ip_address=ip_address,
        device=device,
    )


def adopt_session(request: HttpRequest) -> UserSession:
    """Create a projection row for a session created before lifecycle tracking."""
    session_key = request.session.session_key
    if not session_key or not getattr(request.user, "is_authenticated", False):
        raise ValueError("adopt_session requires an authenticated request with a session")
    now = timezone.now()
    device, ip, user_agent = _request_device(request)
    relative = now + timedelta(hours=settings.DJANKI_SESSION_ABSOLUTE_HOURS)
    request.session["_us_created"] = now.isoformat()
    request.session["_us_last_seen"] = now.isoformat()
    request.session["_us_remember"] = False
    request.session.modified = True
    row, _ = UserSession.objects.update_or_create(
        session_key=session_key,
        defaults={
            "user": cast(WikiUser, request.user),
            "remember": False,
            "user_agent": user_agent,
            "device": device,
            "ip_address": ip,
            "last_seen_at": now,
            "expires_at": relative,
        },
    )
    return row


def enforce_session_lifecycle(request: HttpRequest) -> str | None:
    """Enforce idle/absolute limits, adopt legacy sessions, and record activity."""
    if not getattr(getattr(request, "user", None), "is_authenticated", False):
        return None
    if not request.session.session_key:
        return None
    user = cast(WikiUser, request.user)

    now = timezone.now()
    created = _parse_timestamp(request.session.get("_us_created"))
    last_seen = _parse_timestamp(request.session.get("_us_last_seen"))
    if created is None or last_seen is None:
        adopt_session(request)
        return None

    remember = bool(request.session.get("_us_remember"))
    idle, absolute = session_lifetimes(remember)
    reason: str | None = None
    if now >= created + absolute:
        reason = "expired"
    elif now >= last_seen + idle:
        reason = "idle_timeout"

    if reason is not None:
        device, ip, user_agent = _request_device(request)
        row = UserSession.objects.filter(
            session_key=request.session.session_key,
            user=user,
        ).first()
        if row is not None and row.revoked_at is None:
            row.revoked_at = now
            row.revoked_reason = reason
            row.save(update_fields=["revoked_at", "revoked_reason"])
        audit.record_auth_event(
            event=audit.EVENT_SESSION_EXPIRED,
            user=user,
            identifier=user.get_username(),
            ip_address=ip,
            user_agent=user_agent,
            device=device,
            details={"reason": reason},
        )
        logout(request)
        request.user = AnonymousUser()
        return reason

    interval = timedelta(seconds=getattr(settings, "DJANKI_SESSION_TOUCH_SECONDS", _TOUCH_SECONDS))
    if now - last_seen >= interval:
        request.session["_us_last_seen"] = now.isoformat()
        request.session.modified = True
        UserSession.objects.filter(
            session_key=request.session.session_key,
            user=user,
        ).update(last_seen_at=now)
    return None


def end_session(request: HttpRequest, *, reason: str = "logout") -> None:
    """Mark the current session revoked and record the sign-out."""
    if not getattr(getattr(request, "user", None), "is_authenticated", False):
        return
    user = cast(WikiUser, request.user)
    now = timezone.now()
    device, ip, user_agent = _request_device(request)
    row = UserSession.objects.filter(
        session_key=request.session.session_key,
        user=user,
    ).first()
    if row is not None and row.revoked_at is None:
        row.revoked_at = now
        row.revoked_reason = reason
        row.save(update_fields=["revoked_at", "revoked_reason"])
    audit.record_auth_event(
        event=audit.EVENT_LOGOUT,
        user=user,
        identifier=user.get_username(),
        ip_address=ip,
        user_agent=user_agent,
        device=device,
        details={"reason": reason},
    )


def revoke_session(
    row: UserSession,
    *,
    actor: WikiUser,
    reason: str,
    request: HttpRequest | None = None,
) -> None:
    """Revoke one device by deleting its Django session row."""
    with transaction.atomic():
        Session.objects.filter(session_key=row.session_key).delete()
        if row.revoked_at is None:
            row.revoked_at = timezone.now()
            row.revoked_reason = reason
            row.save(update_fields=["revoked_at", "revoked_reason"])
        audit.record_auth_event(
            event=audit.EVENT_SESSION_REVOKED,
            user=row.user,
            identifier=row.user.get_username(),
            ip_address=row.ip_address,
            user_agent=row.user_agent,
            device=row.device,
            details={
                "session_id": row.pk,
                "reason": reason,
                "actor": actor.get_username(),
            },
        )
    if request is not None and request.session.session_key == row.session_key:
        logout(request)


def revoke_all_sessions(
    user: WikiUser,
    *,
    except_key: str | None = None,
    actor: WikiUser,
    reason: str,
) -> int:
    """Revoke every active session for ``user`` except ``except_key``."""
    now = timezone.now()
    rows = list(
        UserSession.objects.filter(
            user=user,
            revoked_at__isnull=True,
            expires_at__gt=now,
        )
    )
    if except_key:
        rows = [row for row in rows if row.session_key != except_key]
    if not rows:
        return 0
    keys = [row.session_key for row in rows]
    with transaction.atomic():
        Session.objects.filter(session_key__in=keys).delete()
        UserSession.objects.filter(pk__in=[row.pk for row in rows]).update(
            revoked_at=now,
            revoked_reason=reason,
        )
        audit.record_auth_event(
            event=audit.EVENT_SESSIONS_REVOKED,
            user=user,
            identifier=user.get_username(),
            details={
                "count": len(rows),
                "reason": reason,
                "actor": actor.get_username(),
            },
        )
    return len(rows)


def list_active_sessions(user: WikiUser):
    """Return ``user``'s active sessions, most recently seen first."""
    return UserSession.objects.filter(
        user=user,
        revoked_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).order_by("-last_seen_at")


def enforce_device_limit(user: WikiUser, *, current_key: str) -> int:
    """Evict least-recently-used other sessions until the device cap holds."""
    cap = settings.DJANKI_MAX_SESSIONS_PER_USER
    if cap <= 0:
        return 0
    now = timezone.now()
    rows = list(
        UserSession.objects.filter(
            user=user,
            revoked_at__isnull=True,
            expires_at__gt=now,
        ).order_by("last_seen_at")
    )
    excess = len(rows) - cap
    if excess <= 0:
        return 0
    victims = [row for row in rows if row.session_key != current_key][:excess]
    with transaction.atomic():
        for row in victims:
            Session.objects.filter(session_key=row.session_key).delete()
            row.revoked_at = now
            row.revoked_reason = "device_limit"
            row.save(update_fields=["revoked_at", "revoked_reason"])
    if victims:
        audit.record_auth_event(
            event=audit.EVENT_SESSION_REVOKED,
            user=user,
            identifier=user.get_username(),
            details={"count": len(victims), "reason": "device_limit"},
        )
    return len(victims)


def rekey_session(*, old_key: str, new_key: str) -> int:
    """Move a projection row to Django's rotated session key."""
    return UserSession.objects.filter(session_key=old_key).update(session_key=new_key)


def on_password_changed(request: HttpRequest, user: WikiUser) -> None:
    """Keep the caller signed in, re-key their row, and revoke other devices."""
    old_key = request.session.session_key
    update_session_auth_hash(request, user)
    new_key = request.session.session_key
    with transaction.atomic():
        if old_key and new_key and old_key != new_key:
            rekey_session(old_key=old_key, new_key=new_key)
        revoke_all_sessions(
            user,
            except_key=new_key,
            actor=user,
            reason="password_changed",
        )
        device, ip, user_agent = _request_device(request)
        audit.record_auth_event(
            event=audit.EVENT_PASSWORD_CHANGED,
            user=user,
            identifier=user.get_username(),
            ip_address=ip,
            user_agent=user_agent,
            device=device,
        )


def prune_sessions(cutoff: datetime) -> int:
    """Delete projection rows expired or revoked before ``cutoff``."""
    deleted, _ = UserSession.objects.filter(
        Q(expires_at__lt=cutoff) | Q(revoked_at__lt=cutoff)
    ).delete()
    return deleted
