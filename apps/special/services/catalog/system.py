"""System information for the bespoke special pages."""

from __future__ import annotations

import importlib.metadata
import platform
from typing import Any

import django
from django.db.models import Q
from django.utils import timezone

from apps.core.models.page import Page
from apps.core.models.revision import Revision
from apps.file.models import File
from apps.user.models import Block, WikiUser


def statistics_context() -> dict[str, Any]:
    """Return site-wide counts, including rows hidden from the caller."""
    now = timezone.now()
    return {
        "pages": Page.objects.filter(is_deleted=False).count(),
        "revisions": Revision.objects.count(),
        "files": File.objects.filter(is_deleted=False).count(),
        "users": WikiUser.objects.filter(is_deleted=False).count(),
        "active_blocks": Block.objects.filter(
            is_deleted=False,
            unblocked_at__isnull=True,
            start_at__lte=now,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .count(),
        "generated_at": now,
    }


def version_context() -> dict[str, str]:
    """Return runtime and application versions."""
    try:
        app_version = importlib.metadata.version("djanki")
    except importlib.metadata.PackageNotFoundError:
        app_version = "unknown"
    return {
        "app": app_version,
        "django": django.get_version(),
        "python": platform.python_version(),
    }
