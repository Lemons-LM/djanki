"""API token provisioning, rotation and revocation services."""

from __future__ import annotations

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import ContentValidationError
from apps.core.permissions import require
from apps.user.models import ApiToken, WikiUser
from apps.user.services import audit


def _validate_days(days: int | None) -> int:
    """Return a lifetime within the configured bounds, defaulting to the site value."""
    lifetime = settings.DJANKI_API_TOKEN_DAYS if days is None else days
    maximum = settings.DJANKI_API_TOKEN_MAX_DAYS
    if lifetime < 1 or lifetime > maximum:
        raise ContentValidationError(f"Token lifetime must be between 1 and {maximum} days")
    return lifetime


def _require_owner_or_rights(user: WikiUser, actor) -> None:
    """Allow self-service, and require the user-rights permission otherwise."""
    if getattr(actor, "pk", None) != user.pk:
        require(actor, "change_user_rights")


def create_api_token(
    *,
    user: WikiUser,
    label: str,
    days: int | None = None,
    actor,
) -> tuple[ApiToken, str]:
    """Create a token and return its plaintext key exactly once."""
    _require_owner_or_rights(user, actor)
    clean_label = (label or "").strip()
    if not clean_label:
        raise ContentValidationError("A token label is required")
    if not user.is_active or user.is_deleted:
        raise ContentValidationError("Tokens require an active user")
    lifetime = _validate_days(days)
    key = secrets.token_hex(32)
    token = ApiToken.objects.create(
        key=key,
        user=user,
        label=clean_label,
        expires_at=timezone.now() + timedelta(days=lifetime),
        created_ip=getattr(actor, "last_used_ip", None),
    )
    audit.record_auth_event(
        event=audit.EVENT_TOKEN_CREATED,
        user=user,
        identifier=user.get_username(),
        ip_address=token.created_ip,
        details={"token_id": token.pk, "label": token.label, "days": lifetime},
    )
    return token, key


def revoke_api_token(token: ApiToken, *, actor, reason: str = "") -> ApiToken:
    """Revoke one token without revealing its key."""
    _require_owner_or_rights(token.user, actor)
    if token.revoked_at is None:
        token.revoked_at = timezone.now()
        token.revoked_reason = reason
        token.save(update_fields=["revoked_at", "revoked_reason"])
        audit.record_auth_event(
            event=audit.EVENT_TOKEN_REVOKED,
            user=token.user,
            identifier=token.user.get_username(),
            details={"token_id": token.pk, "reason": reason, "label": token.label},
        )
    return token


def rotate_api_token(
    token: ApiToken,
    *,
    days: int | None = None,
    actor,
) -> tuple[ApiToken, str]:
    """Revoke a token and issue a replacement with the same label."""
    _require_owner_or_rights(token.user, actor)
    if token.revoked_at is not None:
        raise ContentValidationError("Token is already revoked")
    _validate_days(days)
    with transaction.atomic():
        revoke_api_token(token, actor=actor, reason="rotated")
        replacement, key = create_api_token(
            user=token.user,
            label=token.label,
            days=days,
            actor=actor,
        )
    audit.record_auth_event(
        event=audit.EVENT_TOKEN_ROTATED,
        user=token.user,
        identifier=token.user.get_username(),
        details={"old_token_id": token.pk, "token_id": replacement.pk},
    )
    return replacement, key


def revoke_all_api_tokens(user: WikiUser, *, reason: str = "") -> int:
    """Revoke every active token for ``user`` (used by reset and deletion)."""
    now = timezone.now()
    tokens = list(ApiToken.objects.filter(user=user, revoked_at__isnull=True))
    if not tokens:
        return 0
    ApiToken.objects.filter(pk__in=[token.pk for token in tokens]).update(
        revoked_at=now,
        revoked_reason=reason,
    )
    audit.record_auth_event(
        event=audit.EVENT_TOKEN_REVOKED,
        user=user,
        identifier=user.get_username(),
        details={"count": len(tokens), "reason": reason},
    )
    return len(tokens)
