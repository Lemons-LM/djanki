"""Page protection services: structured levels and the change log."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from common.utils import actor_name
from apps.core.constants import ProtectionAction, ProtectionLevel
from apps.core.exceptions import ContentValidationError, PageNotFound
from apps.core.models.page import Page
from apps.core.models.protection import PageProtection, ProtectionLog
from apps.core.permissions import require
from apps.core.services.revisions import edit_conflict
from apps.core.services.results import WriteResult


def protect_page(
    *,
    page_id: int,
    author,
    protection: dict[str, str],
    base_revid: int | None = None,
    reason: str = "",
    expires_at=None,
) -> WriteResult[Page]:
    """Update structured page protection rows and append a change log.

    ``protection`` maps an action (``edit``/``move``/``delete``/``create``) to a level
    (``open``/``autoconfirmed``/``sysop``). ``expires_at`` applies to every action in
    the request; ``None`` means indefinite.
    """
    if not isinstance(protection, dict):
        raise ContentValidationError("protection must be an object")
    allowed_actions = {action.value for action in ProtectionAction}
    allowed_levels = {level.value for level in ProtectionLevel}
    for action, level in protection.items():
        if action not in allowed_actions:
            raise ContentValidationError(f"Unknown protection action: {action}")
        if level not in allowed_levels:
            raise ContentValidationError(f"Unknown protection level: {level}")
    if expires_at is not None and expires_at <= timezone.now():
        raise ContentValidationError("expires_at must be in the future")

    with transaction.atomic():
        try:
            page = Page.objects.select_for_update().get(pk=page_id)
        except Page.DoesNotExist as exc:
            raise PageNotFound(details={"page_id": page_id}) from exc
        require(author, "protect", page)
        if base_revid is not None and page.current_revision_id != base_revid:
            raise edit_conflict(base_revid=base_revid, page=page)

        for action, level in protection.items():
            existing = (
                PageProtection.objects.select_for_update().filter(page=page, action=action).first()
            )
            if existing is not None and existing.is_active:
                old_level = existing.level
                old_expires = existing.expires_at
            else:
                old_level = ProtectionLevel.OPEN
                old_expires = None

            if level == ProtectionLevel.OPEN:
                if existing is not None:
                    existing.delete()
            elif existing is None:
                PageProtection.objects.create(
                    page=page,
                    action=action,
                    level=level,
                    expires_at=expires_at,
                    set_by=author,
                    set_by_name=actor_name(author),
                    reason=reason,
                )
            else:
                existing.level = level
                existing.expires_at = expires_at
                existing.set_by = author
                existing.set_by_name = actor_name(author)
                existing.set_at = timezone.now()
                existing.reason = reason
                existing.save(
                    update_fields=[
                        "level",
                        "expires_at",
                        "set_by",
                        "set_by_name",
                        "set_at",
                        "reason",
                    ]
                )

            if old_level != level or old_expires != expires_at:
                ProtectionLog.objects.create(
                    page=page,
                    action=action,
                    old_level=old_level,
                    new_level=level,
                    expires_at=expires_at,
                    reason=reason,
                    changed_by=author,
                    changed_by_name=actor_name(author),
                    revision=page.current_revision,
                )

        page.save(update_fields=["updated_at"])
        return WriteResult(page)
