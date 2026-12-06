"""Synchronize the interface-message projection from page revisions."""

from __future__ import annotations

import re

from django.conf import settings
from django.db import transaction

from apps.core.constants import SlotRole
from apps.core.namespaces import MEDIAWIKI
from apps.core.services.revisions import get_revision_state
from apps.interface.models import InterfaceMessage
from apps.interface.services.messages import invalidate_interface_cache
from common.hooks import hook_registry

_LANGUAGE_TITLE = re.compile(r"^(?P<key>.+)/(?P<language>[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*)$")
"""Match a language subpage such as ``Search pages/zh-hans``."""

RESERVED_MESSAGE_KEYS = frozenset({"Common.css", "Common.js", "Common.json", "Sidebar"})
"""Site-asset and navigation pages that are not ordinary interface messages."""


def supported_languages() -> set[str]:
    """Return configured language codes and their base languages, lower-cased."""
    codes = {code.lower() for code, _ in getattr(settings, "LANGUAGES", [])}
    codes.update(code.split("-", 1)[0] for code in list(codes))
    return codes


def split_message_title(title: str) -> tuple[str, str]:
    """Split a namespace-less title into ``(key, language)``.

    A suffix is a language only when it is configured (or the base language is), so
    ``Foo/bar`` remains a key while ``Edit/zh-hans`` selects Simplified Chinese.
    """
    match = _LANGUAGE_TITLE.match(title)
    if match is None:
        return title, ""
    language = match.group("language").lower()
    if language not in supported_languages():
        return title, ""
    return match.group("key"), language


def _main_text(revision) -> str:
    """Return the raw main-slot text for a revision."""
    return get_revision_state(revision)[SlotRole.MAIN].text


def sync_interface_messages(*, page, revision, properties: dict) -> None:
    """Project a ``MediaWiki:`` page revision into the override table.

    Runs inside the revision transaction. Pages in other namespaces are ignored, so
    this synchronizer is safe to register for every revision.
    """
    if page.namespace != MEDIAWIKI:
        return

    binding = page.title_bindings.filter(is_primary=True, released_at__isnull=True).first()
    if binding is None:
        return
    key, language = split_message_title(binding.display_title)
    text = _main_text(revision)

    InterfaceMessage.objects.filter(page=page).exclude(
        key=key,
        language=language,
    ).delete()
    InterfaceMessage.objects.update_or_create(
        key=key,
        language=language,
        defaults={
            "text": text,
            "page": page,
            "source_revision": revision,
        },
    )
    invalidate_interface_cache()
    # Emit only the plugin-facing event. The page edit already produced the
    # ordinary ``page.edited`` operation-log row; a second row for the same edit
    # would make the log noisy without adding information.
    hook_registry.emit(
        "interface.message_saved",
        event="interface.message_saved",
        target_type="interface_message",
        target_id=page.pk,
        actor=getattr(revision, "author", None),
        target_title=binding.display_title,
        reason="",
        details={"key": key, "language": language, "revision_id": revision.pk},
    )


def release_interface_messages(*, page, revision) -> None:
    """Remove a deleted page's interface overrides and invalidate the cache."""
    if page.namespace != MEDIAWIKI:
        return
    deleted, _ = InterfaceMessage.objects.filter(page=page).delete()
    if deleted:
        invalidate_interface_cache()


def expected_interface_messages() -> set[tuple[str, str, int, int | None, str]]:
    """Return the projection rows implied by current page state.

    Used by ``rebuild_interface_messages --check`` to detect drift without writing.
    """
    from apps.core.models.page import Page
    from apps.core.selectors import active_primary_bindings_prefetch

    expected: set[tuple[str, str, int, int | None, str]] = set()
    pages = (
        Page.objects.filter(namespace=MEDIAWIKI, is_deleted=False)
        .prefetch_related(active_primary_bindings_prefetch())
        .select_related("current_revision")
    )
    for page in pages:
        revision = page.current_revision
        if revision is None:
            continue
        binding = page.primary_binding
        if binding is None:
            continue
        key, language = split_message_title(binding.display_title)
        expected.add((key, language, page.pk, revision.pk, _main_text(revision)))
    return expected


def rebuild_interface_messages(*, check_only: bool = False) -> int:
    """Rebuild the projection or return the number of drifted rows.

    Returns the symmetric difference size in check mode and the number of removed
    rows in rebuild mode.
    """
    expected = expected_interface_messages()
    actual = {
        (row.key, row.language, row.page_id, row.source_revision_id, row.text)
        for row in InterfaceMessage.objects.all()
    }
    if check_only:
        return len(expected.symmetric_difference(actual))

    with transaction.atomic():
        InterfaceMessage.objects.all().delete()
        for key, language, page_id, revision_id, text in expected:
            InterfaceMessage.objects.create(
                key=key,
                language=language,
                page_id=page_id,
                source_revision_id=revision_id,
                text=text,
            )
    invalidate_interface_cache()
    return len(actual)
