"""Typed errors for file write and read services."""

from apps.core.exceptions import DomainError


class FileNotFound(DomainError):
    """The requested file record does not exist or is deleted."""

    code = "file_not_found"
    http_status = 404
    default_message = "File not found"


class FileConflict(DomainError):
    """A title or base revision conflicts with the current file state."""

    code = "file_conflict"
    http_status = 409
    default_message = "The file changed or its title is already in use"
