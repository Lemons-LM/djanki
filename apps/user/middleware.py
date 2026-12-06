"""Request middleware for IP-block enforcement."""

from __future__ import annotations

import ipaddress
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import AnonymousUser
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

from apps.core.exceptions import IpBlocked
from apps.user.authentication import OAuth2IntrospectionAuthentication
from apps.user.models import BotCredential
from apps.user.models.block import Block


def _is_trusted_proxy(ip: str) -> bool:
    """Return whether ``ip`` matches any configured entry in ``DJANKI_TRUSTED_PROXIES``."""
    trusted = getattr(settings, "DJANKI_TRUSTED_PROXIES", ())
    if not trusted:
        return False
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for entry in trusted:
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if address.version == network.version and address in network:
            return True
    return False


def client_ip(request: HttpRequest) -> str | None:
    """Return the client IP, honoring ``X-Forwarded-For`` only from trusted proxies."""
    remote_addr = request.META.get("REMOTE_ADDR")
    if not remote_addr:
        return None
    if _is_trusted_proxy(remote_addr):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        hops = [part.strip() for part in forwarded.split(",") if part.strip()]
        for hop in reversed(hops):
            try:
                ipaddress.ip_address(hop)
            except ValueError:
                continue
            if not _is_trusted_proxy(hop):
                return hop
    return remote_addr


def _has_valid_bot_credential(token_value: str) -> bool:
    """Return whether ``token_value`` matches an active bot credential."""
    credential_id, separator, secret = token_value.partition(":")
    if not separator or not secret:
        return False
    try:
        parsed_id = uuid.UUID(credential_id)
    except ValueError:
        return False
    credential = (
        BotCredential.objects.select_related("user").filter(credential_id=parsed_id).first()
    )
    if (
        credential is None
        or not credential.is_active
        or not credential.user.is_active
        or credential.user.is_deleted
        or not credential.user.has_perm("user.bot")
    ):
        return False
    return check_password(secret, credential.password_hash)


class DeletedUserMiddleware:
    """Discard a session whose account has since been soft-deleted.

    A new login is already rejected by ``WikiUserBackend``; this covers sessions
    created before the account was deleted, which would otherwise keep working
    until they expire.
    """

    def __init__(self, get_response):
        """Store the next middleware/view in the chain."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Log out and anonymize soft-deleted sessions before any view runs."""
        user = getattr(request, "user", None)
        if (
            user is not None
            and getattr(user, "is_authenticated", False)
            and getattr(user, "is_deleted", False)
        ):
            logout(request)
            request.user = AnonymousUser()
        return self.get_response(request)


class UserTimezoneMiddleware:
    """Activate the timezone stored in the session by the preferences page.

    Reading the session instead of the database keeps the middleware free of a
    per-request query; the session value is written at login and whenever the
    preferences form is saved.
    """

    def __init__(self, get_response):
        """Store the next middleware/view in the chain."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Activate the stored timezone for the request and restore the default."""
        name = request.session.get("djanki_timezone") if hasattr(request, "session") else None
        if name:
            try:
                timezone.activate(ZoneInfo(name))
            except (ZoneInfoNotFoundError, ValueError):
                timezone.deactivate()
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()


class BlockedIpMiddleware:
    """Enforce hard anonymous IP blocks and soft edit-only IP blocks.

    Session-authenticated requests (``request.user`` is already populated by
    ``AuthenticationMiddleware``) are governed by the user-targeted block checks in
    ``apps.core.permissions``. Valid token, bot and OAuth2 bearer requests also skip
    hard IP blocks; arbitrary authorization headers do not. Soft blocks still reject
    unsafe methods for authenticated and anonymous clients while allowing safe reads.
    """

    def __init__(self, get_response):
        """Store the next middleware/view in the chain."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Record authenticated IPs and enforce hard/soft IP block semantics."""
        ip = client_ip(request)
        if ip:
            user = getattr(request, "user", None)
            if user is not None and getattr(user, "is_authenticated", False):
                user.record_last_used_ip(ip)

            safe_method = request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}
            has_credentials = self._has_credentials(request)
            if not safe_method or not has_credentials:
                blocks = Block.active_blocks_for_ip(ip)
                soft_blocked = not safe_method and any(block.soft for block in blocks)
                hard_blocked = not has_credentials and any(not block.soft for block in blocks)
                if soft_blocked or hard_blocked:
                    error = IpBlocked(details={"ip": ip})
                    return JsonResponse({"error": error.as_dict()}, status=error.http_status)
        return self.get_response(request)

    @staticmethod
    def _has_credentials(request: HttpRequest) -> bool:
        """Return whether the request carries valid session, token, bot or bearer credentials."""
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            return True
        authorization = request.headers.get("Authorization", "")
        scheme, _, token_key = authorization.partition(" ")
        lowered = scheme.casefold()
        if lowered == "token" and token_key:
            return Token.objects.filter(
                key=token_key,
                user__is_active=True,
                user__is_deleted=False,
            ).exists()
        if lowered == "bot" and token_key:
            return _has_valid_bot_credential(token_key)
        if lowered == "bearer" and token_key:
            try:
                return OAuth2IntrospectionAuthentication().authenticate(request) is not None  # type: ignore[arg-type]
            except AuthenticationFailed:
                return False
        return False
