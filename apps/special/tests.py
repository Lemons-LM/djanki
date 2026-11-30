"""Tests for unified operation history."""

import pytest
from django.utils.translation import gettext, override

from apps.core.services.pages import create_page
from apps.special.models import OperationLog

pytestmark = pytest.mark.django_db


def test_page_mutations_are_recorded_and_queryable(api_client, user):
    """Page operation events are persisted and filtered through the read API."""
    page = create_page(
        title="Logged page",
        main_content="Initial text",
        author=user,
        comment="Create for audit",
    ).value

    entry = OperationLog.objects.get(event="page.created", target_id=page.pk)
    assert entry.actor_id == user.pk
    assert entry.target_title == "Logged page"
    assert entry.reason == "Create for audit"

    response = api_client.get(
        "/api/v1/operations/",
        {"target_type": "page", "target_id": page.pk},
    )

    assert response.status_code == 200
    assert response.data["results"][0]["event"] == "page.created"


def test_operation_filter_rejects_reversed_time_range(api_client):
    """A since filter later than until returns a client validation error."""
    response = api_client.get(
        "/api/v1/operations/",
        {"since": "2025-01-02T00:00:00Z", "until": "2025-01-01T00:00:00Z"},
    )

    assert response.status_code == 400


def test_simplified_chinese_catalog_translates_operation_labels():
    """The shipped Chinese catalog translates operation-history model labels."""
    with override("zh-hans"):
        assert gettext("Operation log") == "操作日志"
