"""Authentication classes that record a user's most recently observed IP."""

from django.contrib.auth.base_user import AbstractBaseUser

from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.request import Request

from apps.user.models import WikiUser


class TrackingTokenAuthentication(TokenAuthentication):
    """Token authentication that records the authenticated request's remote IP."""

    def authenticate(self, request: Request) -> tuple[AbstractBaseUser, Token] | None:
        """Authenticate a token and update the user's last-used IP when valid."""
        authenticated = super().authenticate(request)
        if authenticated is None:
            return None
        user, token = authenticated
        if isinstance(user, WikiUser):
            user.record_last_used_ip(request.META.get("REMOTE_ADDR"))
        return user, token
