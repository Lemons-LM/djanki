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


def test_file_usage_projection_tracks_revision_links(user):
    """Parsed file links create, release and recreate usage bindings."""
    from apps.core.services.pages import create_page, edit_page
    from apps.file.models import FileUsageBinding
    from apps.file.services.usage import rebuild_file_usage_bindings

    page = create_page(
        title="Usage Page",
        main_content="A [[File:Photo.png|thumb]] and [[Image:Other.png]]",
        author=user,
    ).value
    active = FileUsageBinding.objects.filter(page=page, released_at__isnull=True)
    assert {binding.display_title for binding in active} == {"Photo.png", "Other.png"}

    first_revid = page.current_revision_id
    assert first_revid is not None
    second_revid = edit_page(
        page_id=page.pk,
        author=user,
        base_revid=first_revid,
        main="No files here",
    ).value.pk
    assert not FileUsageBinding.objects.filter(page=page, released_at__isnull=True).exists()

    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=second_revid,
        main="[[File:Photo.png]] is back",
    )
    active = FileUsageBinding.objects.filter(page=page, released_at__isnull=True)
    assert [binding.display_title for binding in active] == ["Photo.png"]
    assert rebuild_file_usage_bindings(check_only=True).created == 0


def test_markdown_pages_use_markdown_file_facts(user):
    """Markdown content models project file links through their own fact contract."""
    from apps.core.services.pages import create_page
    from apps.file.models import FileUsageBinding

    page = create_page(
        title="Markdown Usage Page",
        main_content="A [[File:Markdown Photo.png]]",
        author=user,
        content_model="markdown",
    ).value
    assert FileUsageBinding.objects.filter(
        page=page, released_at__isnull=True, display_title="Markdown Photo.png"
    ).exists()


def test_page_delete_releases_and_restore_recreates_file_usage(user):
    """Deleting a page releases usage; restoring the page recreates it."""
    from apps.core.services.pages import create_page, delete_page, restore_page
    from apps.file.models import FileUsageBinding

    page = create_page(
        title="Usage Lifecycle",
        main_content="[[File:Lifecycle.png]]",
        author=user,
    ).value
    revision_id = page.current_revision_id
    assert revision_id is not None
    assert FileUsageBinding.objects.filter(page=page, released_at__isnull=True).exists()

    delete_page(page_id=page.pk, author=user, base_revid=revision_id)
    assert not FileUsageBinding.objects.filter(page=page, released_at__isnull=True).exists()

    restore_page(page_id=page.pk, author=user, base_revid=revision_id)
    active = FileUsageBinding.objects.filter(page=page, released_at__isnull=True)
    assert [binding.display_title for binding in active] == ["Lifecycle.png"]


def test_rebuild_file_usage_reports_and_repairs_drift(user):
    """The rebuild command reports missing bindings and can repair them."""
    from apps.core.services.pages import create_page
    from apps.file.models import FileUsageBinding
    from apps.file.services.usage import rebuild_file_usage_bindings

    page = create_page(
        title="Usage Rebuild",
        main_content="[[File:Rebuild.png]]",
        author=user,
    ).value
    FileUsageBinding.objects.filter(page=page).delete()

    report = rebuild_file_usage_bindings(check_only=True)
    assert report.created == 1
    assert FileUsageBinding.objects.filter(page=page).count() == 0

    rebuild_file_usage_bindings()
    assert FileUsageBinding.objects.filter(page=page, released_at__isnull=True).count() == 1
    assert rebuild_file_usage_bindings(check_only=True).created == 0
