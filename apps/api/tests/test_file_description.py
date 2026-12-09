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


def test_mediawiki_imageinfo_merges_categories(user, settings, tmp_path):
    """``prop=imageinfo|categories`` returns file facts and description categories."""
    settings.MEDIA_ROOT = str(tmp_path)
    client = APIClient()
    client.force_authenticate(user=user)
    client.post(
        "/api/v1/files/",
        {
            "file": SimpleUploadedFile("Media.txt", b"x"),
            "description": "Media file",
            "categories": ["Manuals"],
        },
        format="multipart",
    )

    response = client.get(
        "/api.php",
        {"action": "query", "title": "File:Media.txt", "prop": "imageinfo|categories"},
    )

    assert response.status_code == 200
    page = next(iter(response.data["query"]["pages"].values()))
    assert page["imageinfo"][0]["size"] == 1
    assert page["categories"] == [
        {"ns": 14, "title": "Category:Manuals", "sortkey": "Media.txt"}
    ]


def test_mediawiki_categories_without_description_page_is_missing(user):
    """A File title with no description page returns a missing page entry."""
    from apps.file.models import File

    File.objects.create(
        title="Bare Media.txt",
        namespace=6,
        storage_key="uploads/bare-media",
        original_name="Bare Media.txt",
        mime_type="text/plain",
        size=1,
        sha1="0" * 40,
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get(
        "/api.php",
        {"action": "query", "title": "File:Bare Media.txt", "prop": "categories"},
    )

    assert response.status_code == 200
    page = next(iter(response.data["query"]["pages"].values()))
    assert page["missing"] == ""


def test_mediawiki_imageinfo_accepts_aliases(user, settings, tmp_path):
    """``prop=imageinfo`` follows a description-page alias to the primary file."""
    settings.MEDIA_ROOT = str(tmp_path)
    from apps.core.services.content import copy_properties
    from apps.core.services.pages import edit_page
    from apps.core.services.revisions import get_revision_state
    from apps.file.services.description import description_page

    client = APIClient()
    client.force_authenticate(user=user)
    upload = client.post(
        "/api/v1/files/",
        {"file": SimpleUploadedFile("Real.png", b"png"), "description": "Real file"},
        format="multipart",
    )
    page = description_page(upload.data["title"])
    assert page is not None
    assert page.current_revision is not None
    properties = copy_properties(get_revision_state(page.current_revision)["properties"].as_json())
    properties["titles"]["aliases"] = ["Alias.png"]
    assert page.current_revision_id is not None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=page.current_revision_id,
        properties=properties,
    )

    response = client.get(
        "/api.php",
        {"action": "query", "title": "File:Alias.png", "prop": "imageinfo"},
    )

    assert response.status_code == 200
    page_payload = next(iter(response.data["query"]["pages"].values()))
    assert page_payload["imageinfo"][0]["size"] == 3


def test_file_serving_safety(user, settings, tmp_path):
    """Active content is always served as an attachment with nosniff."""
    settings.MEDIA_ROOT = str(tmp_path)
    client = APIClient()
    client.force_authenticate(user=user)
    payload = b"<html><script>alert(1)</script></html>"

    for name in ("evil.html", "evil.svg", "evil.php"):
        upload = client.post(
            "/api/v1/files/",
            {"file": SimpleUploadedFile(name, payload, content_type="text/html")},
            format="multipart",
        )
        assert upload.status_code == 201
        file_id = upload.data["id"]
        for url in (
            f"/api/v1/files/{file_id}/",
            f"/api/v1/files/{file_id}/inline/",
        ):
            served = client.get(url)
            assert served["Content-Type"] == "application/octet-stream"
            assert served["Content-Disposition"].startswith("attachment;")
            assert served["X-Content-Type-Options"] == "nosniff"


def test_mediawiki_file_page_props_respect_suppression(user, settings, tmp_path):
    """Page-derived props are withheld from readers who cannot see the page."""
    settings.MEDIA_ROOT = str(tmp_path)
    from django.contrib.auth.models import Group

    from apps.file.services.description import description_page
    from tests.factories import make_user

    upload = APIClient()
    upload.force_authenticate(user=user)
    response = upload.post(
        "/api/v1/files/",
        {
            "file": SimpleUploadedFile("Hidden.txt", b"x"),
            "categories": ["Hidden Category"],
        },
        format="multipart",
    )
    page = description_page(response.data["title"])
    assert page is not None
    page.is_suppressed = True
    page.save(update_fields=["is_suppressed"])
    revision = page.current_revision
    assert revision is not None
    revision.suppressed = True
    revision.save(update_fields=["suppressed"])

    member = make_user(username="suppress-reader")
    member.groups.add(Group.objects.get(name="user"))
    client = APIClient()
    client.force_authenticate(user=member)

    payload = client.get(
        "/api.php",
        {
            "action": "query",
            "title": f"File:{response.data['title']}",
            "prop": "imageinfo|categories",
        },
    )

    page_payload = next(iter(payload.data["query"]["pages"].values()))
    assert "imageinfo" in page_payload
    assert "categories" not in page_payload
