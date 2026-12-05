"""Shared constants for the core app."""

from django.db import models


class ContentModel(models.TextChoices):
    """Supported content models for a revision slot."""

    MARKDOWN = "markdown", "Markdown"
    WIKITEXT = "wikitext", "Wikitext"
    TEXT = "text", "Plain text"
    JSON = "json", "JSON"
    CSS = "css", "CSS"
    JS = "js", "JavaScript"


class SlotRole(models.TextChoices):
    """Well-known revision slot roles."""

    MAIN = "main", "Main"
    PROPERTIES = "properties", "Properties"


class ProtectionLevel(models.TextChoices):
    """Page protection levels."""

    OPEN = "open", "Open"
    AUTOCONFIRMED = "autoconfirmed", "Autoconfirmed"
    SYSOP = "sysop", "Sysop"


class ProtectionAction(models.TextChoices):
    """Page actions that can be protected."""

    EDIT = "edit", "Edit"
    MOVE = "move", "Move"
    DELETE = "delete", "Delete"
    CREATE = "create", "Create"


class MergeProposalStatus(models.TextChoices):
    """Lifecycle states of an auto-generated paragraph merge proposal."""

    PENDING = "pending", "Pending review"
    APPLIED = "applied", "Applied"
    REJECTED = "rejected", "Rejected"
    WITHDRAWN = "withdrawn", "Withdrawn"


class MergeChangeType(models.TextChoices):
    """Kinds of paragraph change recorded in a merge proposal item."""

    MODIFIED = "modified", "Modified"
    INSERTED = "inserted", "Inserted"
    DELETED = "deleted", "Deleted"


class MergeDecision(models.TextChoices):
    """Per-paragraph review decision on a merge proposal item."""

    PENDING = "pending", "Pending"
    ADOPTED = "adopted", "Adopted"
    REJECTED = "rejected", "Rejected"


# Paragraph editing locks: claim TTL defaults and the hard ceiling accepted from
# clients. Expired locks are voided lazily on the next read or claim.
PARAGRAPH_LOCK_DEFAULT_TTL_SECONDS = 900
PARAGRAPH_LOCK_MAX_TTL_SECONDS = 3600
