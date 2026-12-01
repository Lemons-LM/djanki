"""Tests for file storage and revision metadata."""

import hashlib

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.file.exceptions import FileConflict
from apps.file.models import FileRevision
from apps.file.services.files import upload_file

pytestmark = pytest.mark.django_db


def test_upload_stores_content_and_versions_existing_titles(user, tmp_path):
    """Uploads create immutable metadata revisions and retain prior content."""
    with override_settings(MEDIA_ROOT=tmp_path):
        first = upload_file(
            uploaded_file=SimpleUploadedFile("photo.png", b"first bytes", content_type="image/png"),
            title="Photo.png",
            author=user,
        ).value
        first_revision_id = first.current_revision_id
        first_key = first.storage_key

        updated = upload_file(
            uploaded_file=SimpleUploadedFile(
                "photo.png", b"second bytes", content_type="image/png"
            ),
            title="Photo.png",
            author=user,
            base_revision=first_revision_id,
            comment="Replace image",
        ).value

        assert updated.pk == first.pk
        assert updated.revision_count == 2
        assert updated.sha1 == hashlib.sha1(b"second bytes").hexdigest()
        assert FileRevision.objects.filter(file=updated).count() == 2
        assert default_storage.exists(first_key)
        assert default_storage.exists(updated.storage_key)


def test_upload_rejects_stale_base_revision_without_leaving_orphaned_content(user, tmp_path):
    """Conflicting replacements delete their temporary stored object."""
    with override_settings(MEDIA_ROOT=tmp_path):
        file_record = upload_file(
            uploaded_file=SimpleUploadedFile("conflict.txt", b"initial"),
            author=user,
        ).value
        stale_revision_id = file_record.current_revision_id
        file_record = upload_file(
            uploaded_file=SimpleUploadedFile("conflict.txt", b"updated"),
            title=file_record.title,
            author=user,
            base_revision=stale_revision_id,
        ).value
        stored_keys = set(FileRevision.objects.values_list("storage_key", flat=True))

        with pytest.raises(FileConflict):
            upload_file(
                uploaded_file=SimpleUploadedFile("conflict.txt", b"stale"),
                title=file_record.title,
                author=user,
                base_revision=stale_revision_id,
            )

        assert set(FileRevision.objects.values_list("storage_key", flat=True)) == stored_keys
        assert file_record.current_revision_id != stale_revision_id


def test_file_api_upload_download_and_revision_history(api_client, tmp_path):
    """The API stores uploads and serves them only as attachments."""
    with override_settings(MEDIA_ROOT=tmp_path):
        response = api_client.post(
            "/api/v1/files/",
            {
                "file": SimpleUploadedFile("served.txt", b"download me"),
                "title": "Served.txt",
            },
            format="multipart",
        )

        assert response.status_code == 201
        file_id = response.data["id"]
        download = api_client.get(f"/api/v1/files/{file_id}/")
        history = api_client.get(f"/api/v1/files/{file_id}/revisions/")

        assert download.status_code == 200
        assert download["Content-Type"] == "application/octet-stream"
        assert download["Content-Disposition"].startswith("attachment;")
        assert b"".join(download.streaming_content) == b"download me"
        assert history.status_code == 200
        assert history.data["results"][0]["revision_number"] == 1
