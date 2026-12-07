"""File upload, versioning, moving and read services."""

from __future__ import annotations

import hashlib
import mimetypes
import uuid

from django.conf import settings
from django.core.files.storage import default_storage
from django.urls import reverse
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils.text import get_valid_filename

from apps.core.exceptions import (
    ContentValidationError,
    InvalidTitle,
    PermissionDenied,
    RevisionStateError,
)
from apps.core.hooks import emit_operation
from apps.core.namespaces import FILE as FILE_NAMESPACE
from apps.core.permissions import can, require
from apps.core.services.moves import move_page
from apps.core.services.results import WriteResult
from apps.core.titles import normalize_title
from apps.file.exceptions import FileConflict, FileNotFound
from apps.file.models import File, FileRevision
from apps.file.services.description import description_page


def _file_metadata(uploaded_file: UploadedFile) -> tuple[str, str, int]:
    """Return canonical SHA-1, safe original name and measured size."""
    raw_name = str(uploaded_file.name or "").replace("\\", "/").rsplit("/", 1)[-1]
    original_name = get_valid_filename(raw_name)
    if not original_name:
        raise ContentValidationError("A valid file name is required")
    maximum_size = getattr(settings, "MAX_FILE_UPLOAD_BYTES", 20 * 1024 * 1024)
    digest = hashlib.sha1()
    size = 0
    for chunk in uploaded_file.chunks():
        size += len(chunk)
        if size > maximum_size:
            raise ContentValidationError(f"File exceeds the {maximum_size}-byte upload limit")
        digest.update(chunk)
    uploaded_file.seek(0)
    return digest.hexdigest(), original_name, size


def upload_file(
    *,
    uploaded_file: UploadedFile,
    author,
    title: str | None = None,
    base_revision: int | None = None,
    comment: str = "",
) -> WriteResult[File]:
    """Create or version a file, storing content before committing its metadata."""
    require(author, "upload")
    sha1, original_name, size = _file_metadata(uploaded_file)
    normalized = normalize_title(title or original_name, FILE_NAMESPACE)
    if normalized.namespace != FILE_NAMESPACE:
        raise InvalidTitle("Files must use the File namespace")
    mime_type = mimetypes.guess_type(original_name)[0] or "application/octet-stream"
    storage_key: str | None = None

    try:
        storage_key = default_storage.save(f"uploads/{uuid.uuid4().hex}", uploaded_file)
        with transaction.atomic():
            file_record = (
                File.objects.select_for_update()
                .filter(
                    namespace=FILE_NAMESPACE,
                    title=normalized.display,
                    is_deleted=False,
                )
                .first()
            )
            if file_record is None:
                if base_revision is not None:
                    raise FileConflict("A new file must not include base_revision")
                file_record = File.objects.create(
                    title=normalized.display,
                    namespace=FILE_NAMESPACE,
                    storage_key=storage_key,
                    original_name=original_name,
                    mime_type=mime_type,
                    size=size,
                    sha1=sha1,
                    uploaded_by=author,
                    revision_count=1,
                )
                revision_number = 1
            else:
                if base_revision is None or file_record.current_revision_id != base_revision:
                    raise FileConflict(
                        details={
                            "base_revision": base_revision,
                            "current_revision": file_record.current_revision_id,
                        }
                    )
                revision_number = file_record.revision_count + 1
                file_record.storage_key = storage_key
                file_record.original_name = original_name
                file_record.mime_type = mime_type
                file_record.size = size
                file_record.sha1 = sha1
                file_record.uploaded_by = author
                file_record.revision_count = revision_number
                file_record.save(
                    update_fields=[
                        "storage_key",
                        "original_name",
                        "mime_type",
                        "size",
                        "sha1",
                        "uploaded_by",
                        "revision_count",
                    ]
                )

            revision = FileRevision.objects.create(
                file=file_record,
                revision_number=revision_number,
                storage_key=storage_key,
                original_name=original_name,
                mime_type=mime_type,
                size=size,
                sha1=sha1,
                uploaded_by=author,
                comment=comment,
            )
            file_record.current_revision = revision
            file_record.save(update_fields=["current_revision"])
            emit_operation(
                "file.uploaded",
                target_type="file",
                target_id=file_record.pk,
                actor=author,
                target_title=normalized.full_title,
                reason=comment,
                details={
                    "revision_id": revision.pk,
                    "revision_number": revision_number,
                    "size": size,
                    "sha1": sha1,
                },
            )
            return WriteResult(file_record)
    except IntegrityError as exc:
        if storage_key is not None:
            default_storage.delete(storage_key)
        raise FileConflict(details={"title": normalized.full_title}) from exc
    except Exception:
        if storage_key is not None:
            default_storage.delete(storage_key)
        raise


def move_file(*, file_id: int, new_title: str, author) -> WriteResult[File]:
    """Move a file record, moving its description page when one exists.

    Renaming follows page-move semantics, so it requires ``core.move_page`` and
    ``core.edit_page``. A description page is moved with a redirect left behind;
    the title-change projection renames the ``File`` row inside that transaction.
    """
    require(author, "move")
    require(author, "edit")
    normalized = normalize_title(new_title, FILE_NAMESPACE)
    if normalized.namespace != FILE_NAMESPACE:
        raise InvalidTitle("Files must remain in the File namespace")
    try:
        with transaction.atomic():
            try:
                file_record = File.objects.select_for_update().get(pk=file_id, is_deleted=False)
            except File.DoesNotExist as exc:
                raise FileNotFound(details={"file_id": file_id}) from exc
            if (
                File.objects.filter(
                    namespace=FILE_NAMESPACE,
                    title=normalized.display,
                    is_deleted=False,
                )
                .exclude(pk=file_record.pk)
                .exists()
            ):
                raise FileConflict(details={"title": normalized.full_title})
            old_title = file_record.title
            page = description_page(old_title)
            if page is not None:
                if page.current_revision_id is None:
                    raise RevisionStateError("The description page has no current revision")
                move_page(
                    page_id=page.pk,
                    new_title=normalized.display,
                    author=author,
                    base_revid=page.current_revision_id,
                    reason=f"Moved file to {normalized.display}",
                    create_redirect=True,
                )
                file_record.refresh_from_db()
            else:
                file_record.title = normalized.display
                file_record.save(update_fields=["title"])
            emit_operation(
                "file.moved",
                target_type="file",
                target_id=file_record.pk,
                actor=author,
                target_title=file_record.title,
                details={"old_title": old_title, "new_title": file_record.title},
            )
            return WriteResult(file_record)
    except IntegrityError as exc:
        raise FileConflict(details={"title": normalized.full_title}) from exc


def file_for_read(*, file_id: int, user: object) -> File:
    """Return a live file after applying the site's read policy."""
    if not can(user, "read"):
        raise PermissionDenied("You may not read files")
    try:
        return File.objects.select_related("current_revision").get(
            pk=file_id,
            is_deleted=False,
        )
    except File.DoesNotExist as exc:
        raise FileNotFound(details={"file_id": file_id}) from exc


def file_revision_history(file_record: File) -> QuerySet[FileRevision]:
    """Return a file's immutable metadata revisions, newest first."""
    return file_record.revisions.select_related("uploaded_by").order_by("-revision_number")


def image_url_map(text: str) -> dict[str, str]:
    """Return file-name to download-URL mappings for the files linked in ``text``."""
    from apps.core.exceptions import InvalidTitle
    from apps.core.namespaces import FILE
    from apps.core.services.parser import parse_wikitext
    from apps.core.titles import normalize_title
    from apps.file.models import File

    names: set[str] = set()
    for raw in parse_wikitext(text).images:
        try:
            normalized = normalize_title(raw, FILE)
        except InvalidTitle:
            continue
        if normalized.namespace == FILE:
            names.add(normalized.display)
    if not names:
        return {}
    records = File.objects.filter(
        namespace=FILE,
        title__in=list(names),
        is_deleted=False,
    )
    return {
        record.title: reverse("api-file-inline", kwargs={"file_id": record.pk})
        for record in records
    }
