"""Tests for the projection registry and cross-app decoupling seams."""

import pytest

from apps.core.projections import registered_projections, sync_projections

pytestmark = pytest.mark.django_db


def test_property_app_registers_category_projection():
    """The property app registers its synchronizer at startup."""
    assert "category_bindings" in registered_projections()


def test_sync_projections_updates_categories(user, page):
    """The registry call reconciles category bindings like the direct call."""
    properties = {
        "schema": 1,
        "titles": {"primary": "Main Page", "aliases": []},
        "categories": ["People"],
    }
    sync_projections(page=page, revision=page.current_revision, properties=properties)
    keys = set(
        page.category_bindings.filter(released_at__isnull=True).values_list(
            "normalized_title", flat=True
        )
    )
    assert keys == {"people"}


def test_sync_projections_releases_removed_categories(user, page):
    """A later sync without the category releases the binding."""
    properties = {
        "schema": 1,
        "titles": {"primary": "Main Page", "aliases": []},
        "categories": ["People"],
    }
    sync_projections(page=page, revision=page.current_revision, properties=properties)
    removed = dict(properties)
    removed["categories"] = []
    sync_projections(page=page, revision=page.current_revision, properties=removed)
    assert page.category_bindings.filter(released_at__isnull=True).count() == 0
    assert page.category_bindings.count() == 1  # history preserved
