"""Shared pytest fixtures."""

import pytest
from rest_framework.test import APIClient

from tests.factories import make_page, make_user


@pytest.fixture(autouse=True)
def _locmem_email(settings):
    """Capture outgoing mail in ``django.core.mail.outbox`` during tests."""
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"


@pytest.fixture
def user(db):
    """Return a superuser for service-level tests."""
    return make_user(username="alice", superuser=True, is_staff=True)


@pytest.fixture
def plain_user(db):
    """Return a regular, non-privileged user."""
    return make_user(username="bob")


@pytest.fixture
def page(user):
    """Create a page with a primary title and no aliases."""
    return make_page(title="Main Page", main="Hello", author=user)


@pytest.fixture
def api_client(user):
    """Return an authenticated DRF client."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client
