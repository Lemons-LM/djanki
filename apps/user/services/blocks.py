"""Block and unblock services for users, IP addresses and IP ranges."""

from __future__ import annotations

import ipaddress

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.hooks import emit_operation
from apps.core.permissions import require
from apps.user.exceptions import InvalidBlock
from apps.user.models.block import Block
from apps.user.services.sessions import revoke_all_sessions
from common.utils import actor_name


def _validate_expiry(expires_at) -> None:
    """Reject expiries in the past."""
    if expires_at is not None and expires_at <= timezone.now():
        raise InvalidBlock("expires_at must be in the future")


def block_user(
    *,
    target,
    blocked_by,
    reason: str = "",
    expires_at=None,
    autoblock: bool = False,
    no_create: bool = False,
    revoke_sessions: bool | None = None,
) -> Block:
    """Create a block for user ``target``.

    ``expires_at=None`` means an indefinite block. Past expiries and self-blocks are
    rejected. Requires the ``user.block_user`` permission. ``revoke_sessions=None``
    follows ``DJANKI_REVOKE_SESSIONS_ON_BLOCK``; otherwise the flag decides whether
    the target's active sessions are revoked with the block.
    """
    require(blocked_by, "block")
    if target.pk == getattr(blocked_by, "pk", None):
        raise InvalidBlock("You cannot block yourself")
    if getattr(target, "is_deleted", False):
        raise InvalidBlock("Cannot block a deleted user")
    _validate_expiry(expires_at)

    with transaction.atomic():
        block = _place_block(
            target=target,
            blocked_by=blocked_by,
            reason=reason,
            expires_at=expires_at,
            autoblock=autoblock,
            no_create=no_create,
        )
        if autoblock and target.last_used_ip:
            ip = str(ipaddress.ip_address(target.last_used_ip))
            _place_block(
                target_ip=ip,
                blocked_by=blocked_by,
                reason=reason,
                expires_at=expires_at,
                autoblock=True,
                no_create=no_create,
                soft=True,
                autoblock_source=block,
            )
        should_revoke = (
            settings.DJANKI_REVOKE_SESSIONS_ON_BLOCK if revoke_sessions is None else revoke_sessions
        )
        if should_revoke:
            revoke_all_sessions(target, actor=blocked_by, reason="blocked")
        return block


def block_ip(
    *,
    blocked_by,
    reason: str = "",
    expires_at=None,
    ip: str | None = None,
    range: str | None = None,
    autoblock: bool = False,
    soft: bool = False,
    no_create: bool = False,
) -> Block:
    """Create a block against an IP address or CIDR range.

    Ranges accept MediaWiki-style width bounds: IPv4 ``/16`` or narrower, IPv6
    ``/64`` or narrower. Requires the ``user.block_user`` permission.

    Raises:
        InvalidBlock: If neither or both of ``ip``/``range`` are given, if the
            value is not a valid address/CIDR, or the expiry is in the past.
    """
    require(blocked_by, "block")
    _validate_expiry(expires_at)
    if (ip is None) == (range is None):
        raise InvalidBlock("Provide exactly one of target_ip or target_range")

    try:
        if ip is not None:
            normalized_ip = str(ipaddress.ip_address(ip))
            return _place_block(
                target_ip=normalized_ip,
                blocked_by=blocked_by,
                reason=reason,
                expires_at=expires_at,
                autoblock=autoblock,
                soft=soft,
                no_create=no_create,
            )
        if range is None:  # unreachable after the guard above; keeps types honest
            raise InvalidBlock("Provide exactly one of target_ip or target_range")
        normalized_range = Block.normalize_range(range)
    except ValueError as exc:
        raise InvalidBlock(str(exc)) from exc

    return _place_block(
        target_range=normalized_range,
        blocked_by=blocked_by,
        reason=reason,
        expires_at=expires_at,
        autoblock=autoblock,
        soft=soft,
        no_create=no_create,
    )


def _place_block(
    *,
    blocked_by,
    reason: str = "",
    expires_at=None,
    autoblock: bool = False,
    soft: bool = False,
    no_create: bool = False,
    target=None,
    target_ip: str | None = None,
    target_range: str | None = None,
    autoblock_source: Block | None = None,
) -> Block:
    """Insert one block row for any target kind inside a transaction."""
    with transaction.atomic():
        block = Block.objects.create(
            target=target,
            target_ip=target_ip,
            target_range=target_range or "",
            blocked_by=blocked_by,
            blocked_by_name=actor_name(blocked_by),
            reason=reason,
            expires_at=expires_at,
            autoblock=autoblock,
            soft=soft,
            no_create=no_create,
            autoblock_source=autoblock_source,
        )
        if target is not None:
            target_type = "user"
            target_id = target.pk
            target_title = target.get_username()
        elif target_ip is not None:
            target_type = "ip"
            target_id = None
            target_title = target_ip
        else:
            target_type = "ip_range"
            target_id = None
            target_title = target_range or ""
        emit_operation(
            "user.blocked",
            target_type=target_type,
            target_id=target_id,
            actor=blocked_by,
            target_title=target_title,
            reason=reason,
            details={
                "block_id": block.pk,
                "expires_at": expires_at.isoformat() if expires_at is not None else None,
                "autoblock": autoblock,
                "soft": soft,
                "no_create": no_create,
                "autoblock_source_id": autoblock_source.pk if autoblock_source else None,
            },
        )
        return block


def unblock_user(*, target, unblocked_by, reason: str = "") -> int:
    """Lift every currently active block for user ``target``.

    Returns:
        The number of blocks that were lifted.

    Requires the ``user.unblock_user`` permission.
    """
    require(unblocked_by, "unblock")
    now = timezone.now()
    with transaction.atomic():
        active_blocks = Block.active_for(target)
        block_ids = list(active_blocks.values_list("pk", flat=True))
        lifted = active_blocks.update(
            unblocked_at=now,
            unblocked_by=unblocked_by,
            unblocked_by_name=actor_name(unblocked_by),
            unblock_reason=reason,
        )
        derived_blocks = Block.objects.filter(
            autoblock_source_id__in=block_ids,
            unblocked_at__isnull=True,
            is_deleted=False,
            start_at__lte=now,
        ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        derived_lifted = derived_blocks.update(
            unblocked_at=now,
            unblocked_by=unblocked_by,
            unblocked_by_name=actor_name(unblocked_by),
            unblock_reason=reason,
        )
        total_lifted = lifted + derived_lifted
        if total_lifted:
            emit_operation(
                "user.unblocked",
                target_type="user",
                target_id=target.pk,
                actor=unblocked_by,
                target_title=target.get_username(),
                reason=reason,
                details={"blocks_lifted": total_lifted},
            )
        return total_lifted


def unblock_ip(
    *,
    unblocked_by,
    reason: str = "",
    ip: str | None = None,
    range: str | None = None,
) -> int:
    """Lift every active block covering an IP address or an exact CIDR range.

    Returns:
        The number of blocks that were lifted.

    Requires the ``user.unblock_user`` permission.
    """
    require(unblocked_by, "unblock")
    if (ip is None) == (range is None):
        raise InvalidBlock("Provide exactly one of target_ip or target_range")
    now = timezone.now()
    with transaction.atomic():
        try:
            if ip is not None:
                target_type = "ip"
                target_title = str(ipaddress.ip_address(ip))
                queryset = Block.objects.filter(
                    target__isnull=True,
                    target_ip=target_title,
                    unblocked_at__isnull=True,
                    is_deleted=False,
                    start_at__lte=now,
                )
            else:
                if range is None:  # unreachable after the guard above
                    raise InvalidBlock("Provide exactly one of target_ip or target_range")
                target_type = "ip_range"
                target_title = Block.normalize_range(range)
                queryset = Block.objects.filter(
                    target__isnull=True,
                    target_range=target_title,
                    unblocked_at__isnull=True,
                    is_deleted=False,
                    start_at__lte=now,
                )
        except ValueError as exc:
            raise InvalidBlock(str(exc)) from exc
        queryset = queryset.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        lifted = queryset.update(
            unblocked_at=now,
            unblocked_by=unblocked_by,
            unblocked_by_name=actor_name(unblocked_by),
            unblock_reason=reason,
        )
        if lifted:
            emit_operation(
                "user.unblocked",
                target_type=target_type,
                target_id=None,
                actor=unblocked_by,
                target_title=target_title,
                reason=reason,
                details={"blocks_lifted": lifted},
            )
        return lifted


def active_blocks(target):
    """Return the blocks currently applying to user ``target``."""
    return Block.active_for(target)
