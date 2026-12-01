"""Request middleware for IP-block enforcement."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse, JsonResponse
from rest_framework.authtoken.models import Token

from apps.core.exceptions import IpBlocked
from apps.user.models.block import Block


class BlockedIpMiddleware:
    """Enforce hard anonymous IP blocks and soft edit-only IP blocks.

    Session-authenticated requests (``request.user`` is already populated by
    ``AuthenticationMiddleware``) are governed by the user-targeted block checks in
    ``apps.core.permissions``. Valid token-authenticated requests also skip hard IP
    blocks; arbitrary authorization headers do not. Soft blocks still reject unsafe
    methods for authenticated and anonymous clients while allowing safe reads.
    """

    def __init__(self, get_response):
        """Store the next middleware/view in the chain."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Record authenticated IPs and enforce hard/soft IP block semantics."""
        ip = request.META.get("REMOTE_ADDR")
        if ip:
            user = getattr(request, "user", None)
            authenticated = user is not None and getattr(user, "is_authenticated", False)
            if authenticated:
                user.record_last_used_ip(ip)

            safe_method = request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}
            has_credentials = self._has_credentials(request)
            if not safe_method or not has_credentials:
                blocks = Block.active_blocks_for_ip(ip)
                soft_blocked = not safe_method and any(block.soft for block in blocks)
                hard_blocked = not has_credentials and any(
                    not block.soft for block in blocks
                )
                if soft_blocked or hard_blocked:
                    error = IpBlocked(details={"ip": ip})
                    return JsonResponse({"error": error.as_dict()}, status=error.http_status)
        return self.get_response(request)

    @staticmethod
    def _has_credentials(request: HttpRequest) -> bool:
        """Return whether the request carries session or token credentials."""
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            return True
        authorization = request.headers.get("Authorization", "")
        scheme, _, token_key = authorization.partition(" ")
        if scheme.casefold() == "token" and token_key:
            return Token.objects.filter(
                key=token_key,
                user__is_active=True,
                user__is_deleted=False,
            ).exists()
        return False
