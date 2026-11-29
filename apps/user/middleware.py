"""Request middleware for IP-block enforcement."""

from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

from apps.core.exceptions import IpBlocked
from apps.user.models.block import Block


class BlockedIpMiddleware:
    """Reject anonymous requests from actively blocked IPs or ranges.

    Session-authenticated requests (``request.user`` is already populated by
    ``AuthenticationMiddleware``) are governed by the user-targeted block checks in
    ``apps.core.permissions``. Token-authenticated requests only resolve their user
    inside DRF, so they are recognized here by the ``Authorization`` header and also
    skip the IP check. This middleware closes the gap for unauthenticated traffic.
    """

    def __init__(self, get_response):
        """Store the next middleware/view in the chain."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Enforce anonymous IP blocks, then hand off to the rest of the chain."""
        if self._has_credentials(request):
            return self.get_response(request)
        ip = request.META.get("REMOTE_ADDR")
        if ip and Block.active_blocks_for_ip(ip):
            error = IpBlocked(details={"ip": ip})
            return JsonResponse({"error": error.as_dict()}, status=error.http_status)
        return self.get_response(request)

    @staticmethod
    def _has_credentials(request: HttpRequest) -> bool:
        """Return whether the request carries session or token credentials."""
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            return True
        if "authorization" in request.headers:
            return True
        session = getattr(request, "session", None)
        if session is not None and session.get("_auth_user_id"):
            return True
        return bool(request.COOKIES.get(settings.SESSION_COOKIE_NAME))
