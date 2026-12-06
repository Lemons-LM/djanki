"""Build the ``Special:AllMessages`` catalogue."""

from __future__ import annotations

from apps.core.selectors import active_primary_bindings_prefetch
from apps.interface.constants import RESERVED_MESSAGE_KEYS
from apps.interface.models import InterfaceMessage
from apps.interface.services.messages import (
    default_for,
    language_chain,
    message_defaults,
    normalize_language,
)


def message_catalog(
    *,
    language: str | None = None,
    query: str = "",
) -> list[dict[str, object]]:
    """Return one row per known key with its default and effective override.

    The catalogue resolves each key through the same language fallback chain as
    :func:`apps.interface.services.messages.resolve_interface_text`, so "current
    text" is what a reader actually sees. Rows for other languages remain visible
    through the projection admin and the page history.
    """
    normalized = normalize_language(language)
    chain = language_chain(normalized)
    rows = list(
        InterfaceMessage.objects.select_related("page").prefetch_related(
            active_primary_bindings_prefetch("page__title_bindings")
        )
    )
    by_key_language: dict[tuple[str, str], InterfaceMessage] = {}
    keys = set(message_defaults())
    for row in rows:
        by_key_language[(row.key, row.language)] = row
        keys.add(row.key)

    needle = query.strip().casefold()
    catalogue: list[dict[str, object]] = []
    for key in sorted(keys):
        english = default_for(key)
        effective = next(
            (
                by_key_language[(key, language)]
                for language in chain
                if (key, language) in by_key_language
            ),
            None,
        )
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
