"""Tests for file description metadata in the REST API."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def test_api_upload_creates_description_page(user, settings, tmp_path):
    """Upload metadata is stored on the description page and echoed back."""
    settings.MEDIA_ROOT = str(tmp_path)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        "/api/v1/files/",
        {
            "file": SimpleUploadedFile("Api.txt", b"x"),
            "description": "From API",
            "license": "CC0-1.0",
            "categories": ["Api Docs"],
        },
        format="multipart",
    )

    assert response.status_code == 201
    assert response.data["description"] == "From API"
    assert response.data["license"] == "CC0-1.0"
    assert response.data["categories"] == ["Api Docs"]
