"""File title synchronization with description page renames."""

from __future__ import annotations

from apps.core.exceptions import TitleConflict
from apps.core.namespaces import FILE
from apps.file.models import File


def sync_file_title(*, page, old_title: str, new_title: str) -> None:
    """Rename the File row when its description page's primary title changes.

    Runs inside the revision transaction. A title already owned by another active
    file raises ``TitleConflict`` so the whole revision rolls back.
    """
    if page.namespace != FILE or not old_title or not new_title:
        return
    if page.redirect_target_id is not None:
        # A redirect page sharing the file's title is not its description page.
        return
    if old_title == new_title:
        return
    file_record = (
        File.objects.select_for_update()
        .filter(namespace=FILE, title=old_title, is_deleted=False)
        .first()
    )
    if file_record is None:
        return
    conflict = (
        File.objects.filter(namespace=FILE, title=new_title, is_deleted=False)
        .exclude(pk=file_record.pk)
        .exists()
    )
    if conflict:
        raise TitleConflict(details={"title": new_title})
    file_record.title = new_title
    file_record.save(update_fields=["title"])
