"""Catalogue of tabular special-page listings."""

from __future__ import annotations

from apps.special.services.listings import Listing

from .files import CATALOG as FILE_CATALOG
from .links import CATALOG as LINK_CATALOG
from .pages import CATALOG as PAGE_CATALOG
from .users import CATALOG as USER_CATALOG

CATALOG: dict[str, Listing] = {
    **PAGE_CATALOG,
    **FILE_CATALOG,
    **LINK_CATALOG,
    **USER_CATALOG,
}
"""All registered listings, keyed by route slug."""

__all__ = ["CATALOG"]
