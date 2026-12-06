"""Tests for page creation, editing and revision invariants."""

import pytest
from django.contrib.auth.models import Group

from apps.core.exceptions import EditConflict, PermissionDenied, TitleConflict
from apps.core.models.page import Page
from apps.core.models.title_binding import TitleBinding
from apps.core.services.pages import create_page, edit_page, suppress_revision
from apps.core.services.revisions import get_revision_state
from apps.core.services.titles import rebuild_title_bindings, resolve_title
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def test_create_page_creates_two_slots_and_primary_binding(user):
    """A new page has a full slot map and exactly one active primary title."""
    page = create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Main Page", "aliases": ["Home"]},
        },
    ).value

    assert page.current_revision is not None
    state = get_revision_state(page.current_revision)
    assert set(state) == {"main", "properties"}
    assert page.revision_count == 1

    active = page.title_bindings.filter(released_at__isnull=True)
    assert active.count() == 2
    assert active.filter(is_primary=True).count() == 1
    assert page.primary_title == "Main Page"


def test_edit_reuses_unchanged_slots(user, page):
    """Editing main content reuses the current properties Content row."""
    state_before = get_revision_state(page.current_revision)
    revision = edit_page(
        page_id=page.pk,
        author=user,
        base_revid=page.current_revision_id,
        main="Hello again",
    ).value
    state_after = get_revision_state(revision)

    assert state_after["properties"].pk == state_before["properties"].pk
    assert state_after["main"].pk != state_before["main"].pk


def test_edit_reuses_main_when_only_properties_change(user, page):
    """Editing properties reuses the current main Content row."""
    state_before = get_revision_state(page.current_revision)
    revision = edit_page(
        page_id=page.pk,
        author=user,
        base_revid=page.current_revision_id,
        properties={
            "schema": 1,
            "titles": {"primary": "Main Page", "aliases": ["Home"]},
        },
    ).value
    state_after = get_revision_state(revision)

    assert state_after["main"].pk == state_before["main"].pk
    assert state_after["properties"].pk != state_before["properties"].pk


def test_additional_slot_roles_and_models_survive_complete_revisions(user):
    """Named extension slots persist and are copied through later revisions."""
    page = create_page(
        title="Extensible Slots",
        main_content="Main",
        author=user,
        additional_slots={
            "footer": ("text", "Footer text"),
            "metadata": ("json", {"version": 1}),
        },
    ).value

    initial_revision = page.current_revision
    assert initial_revision is not None
    first_state = get_revision_state(initial_revision)
    assert first_state["footer"].text == "Footer text"
    assert first_state["metadata"].as_json() == {"version": 1}

    base_revid = page.current_revision_id
    assert base_revid is not None
    revision = edit_page(
        page_id=page.pk,
        author=user,
        base_revid=base_revid,
        main="Updated main",
        additional_slots={"footer": ("custom-text", "Updated footer")},
    ).value

    updated_state = get_revision_state(revision)
    assert updated_state["footer"].content_model == "custom-text"
    assert updated_state["footer"].text == "Updated footer"
    assert updated_state["metadata"].pk == first_state["metadata"].pk


def test_stale_base_revid_rolls_back(user, page):
    """A stale edit raises and leaves the page unchanged."""
    old_revid = page.current_revision_id
    new_revision = edit_page(
        page_id=page.pk,
        author=user,
        base_revid=old_revid,
        main="First edit",
    ).value

    with pytest.raises(EditConflict):
        edit_page(
            page_id=page.pk,
            author=user,
            base_revid=old_revid,
            main="Stale edit",
        )

    page.refresh_from_db()
    assert page.current_revision_id == new_revision.pk
    assert page.revision_count == 2


def test_alias_resolves_to_primary(user):
    """An alias resolves to the page's canonical primary title."""
    page = create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Main Page", "aliases": ["Home"]},
        },
    ).value

    resolution = resolve_title("Home")
    assert resolution.page.pk == page.pk
    assert resolution.is_alias is True
    assert resolution.canonical_binding.display_title == "Main Page"


def test_removed_alias_keeps_history(user):
    """Removing an alias releases its binding but keeps the page association."""
    page = create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Main Page", "aliases": ["Home"]},
        },
    ).value
    revid = page.current_revision_id
    assert revid is not None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=revid,
        properties={"schema": 1, "titles": {"primary": "Main Page", "aliases": []}},
    )

    released = TitleBinding.objects.get(
        normalized_title="home",
        released_at__isnull=False,
    )
    assert released.page_id == page.pk


def test_title_rebuild_is_idempotent(user, page):
    """A healthy projection reports no changes in check mode."""
    report = rebuild_title_bindings(check_only=True)
    assert report.released == 0
    assert report.created == 0
    assert report.conflicts == 0


def test_title_conflict_is_rejected(user):
    """A title active on one page cannot be claimed by another."""
    create_page(title="Other Page", main_content="Other", author=user)

    with pytest.raises(TitleConflict):
        create_page(
            title="Second Page",
            main_content="Second",
            author=user,
            properties={
                "schema": 1,
                "titles": {"primary": "Second Page", "aliases": ["Other Page"]},
            },
        )

    assert Page.objects.count() == 1


def test_ordinary_editor_cannot_republish_a_suppressed_current_revision(user):
    """A suppressed current revision must not be copied into a new visible one."""
    editor = make_user(username="suppressed-editor")
    editor.groups.add(Group.objects.get(name="user"))
    page = create_page(title="Hidden", main_content="secret", author=user).value
    revision_id = page.current_revision_id
    assert revision_id is not None

    suppress_revision(revision_id=revision_id, author=user, suppressed=True)

    with pytest.raises(PermissionDenied):
        edit_page(
            page_id=page.pk,
            author=editor,
            base_revid=revision_id,
            main="public",
        )
    with pytest.raises(PermissionDenied):
        edit_page(
            page_id=page.pk,
            author=editor,
            base_revid=revision_id,
            properties={"schema": 1, "titles": {"primary": "Hidden"}, "categories": ["Leak"]},
        )

    page.refresh_from_db()
    assert page.revision_count == 1
