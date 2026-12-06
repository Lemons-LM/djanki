"""Build the ``Special:AllMessages`` catalogue."""

from __future__ import annotations

from apps.core.selectors import active_primary_bindings_prefetch
from apps.interface.models import InterfaceMessage
from apps.interface.services.messages import (
    default_for,
    known_message_keys,
    normalize_language,
)
from apps.interface.services.projection import RESERVED_MESSAGE_KEYS


def message_catalog(
    *,
    language: str | None = None,
    query: str = "",
) -> list[dict[str, object]]:
    """Return one row per known key with its default and effective override.

    The catalogue shows the site-default page and the current language's subpage.
    Rows for other languages remain visible through the projection admin and the
    page history; this page optimizes for "what does a reader see right now".
    """
    normalized = normalize_language(language)
    rows = list(
        InterfaceMessage.objects.select_related("page").prefetch_related(
            active_primary_bindings_prefetch("page__title_bindings")
        )
    )
    by_key_language: dict[tuple[str, str], InterfaceMessage] = {}
    keys = set(known_message_keys())
    for row in rows:
        by_key_language[(row.key, row.language)] = row
        keys.add(row.key)

    needle = query.strip().casefold()
    catalogue: list[dict[str, object]] = []
    for key in sorted(keys):
        english = default_for(key)
        site_row = by_key_language.get((key, ""))
        language_row = by_key_language.get((key, normalized)) if normalized else None
        effective = language_row or site_row
        text = effective.text if effective is not None else english
        if needle and needle not in key.casefold() and needle not in text.casefold():
            continue
        catalogue.append(
            {
                "key": key,
                "default": english,
                "text": text,
                "overridden": effective is not None,
                "source_language": effective.language if effective is not None else "",
                "page_title": effective.page.primary_title if effective is not None else "",
                "page_id": effective.page_id if effective is not None else None,
                "is_site_asset": key in RESERVED_MESSAGE_KEYS,
            }
        )
    return catalogue
