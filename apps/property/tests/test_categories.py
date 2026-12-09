"""Tests for category binding projection."""

import pytest

from apps.core.services.moves import move_page
from apps.core.services.pages import create_page, delete_page, edit_page
from apps.core.services.revisions import get_revision_state
from apps.property.models import CategoryBinding
from apps.property.selectors import category_members, hidden_category_keys
from apps.property.services.categories import rebuild_category_bindings

pytestmark = pytest.mark.django_db


def properties(categories, title="Main Page"):
    """Return a complete properties object with the given categories."""
    return {
        "schema": 1,
        "titles": {"primary": title, "aliases": []},
        "categories": categories,
    }


def test_create_page_syncs_categories(user):
    """Categories in the properties slot create active bindings."""
    page = create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties=properties(["Category:People", "Category:Stubs"]),
    ).value

    active = page.category_bindings.filter(released_at__isnull=True)
    assert active.count() == 2
    assert set(active.values_list("display_title", flat=True)) == {"People", "Stubs"}


def test_removed_category_keeps_history(user):
    """Removing a category releases its binding without deleting history."""
    page = create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties=properties(["Category:People", "Category:Stubs"]),
    ).value
    revid = page.current_revision_id
    assert revid is not None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=revid,
        properties=properties(["Category:People"]),
    )

    released = CategoryBinding.objects.get(
        page=page,
        normalized_title="stubs",
        released_at__isnull=False,
    )
    assert released.page_id == page.pk
    assert page.category_bindings.filter(released_at__isnull=True).count() == 1


def test_multiple_pages_can_share_a_category(user):
    """Category membership is not globally unique across pages."""
    first = create_page(
        title="First",
        main_content="One",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "First", "aliases": []},
            "categories": ["Category:People"],
        },
    ).value
    second = create_page(
        title="Second",
        main_content="Two",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Second", "aliases": []},
            "categories": ["Category:People"],
        },
    ).value

    assert (
        CategoryBinding.objects.filter(
            normalized_title="people",
            released_at__isnull=True,
        ).count()
        == 2
    )
    assert first.pk != second.pk


def test_delete_releases_categories(user):
    """Soft-deleting a page releases its category bindings."""
    page = create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties=properties(["Category:People"]),
    ).value
    revid = page.current_revision_id
    assert revid is not None
    delete_page(
        page_id=page.pk,
        author=user,
        base_revid=revid,
    )
    assert page.category_bindings.filter(released_at__isnull=True).count() == 0


def test_rebuild_is_idempotent(user):
    """A healthy category projection reports no changes."""
    create_page(
        title="Main Page",
        main_content="Hello",
        author=user,
        properties=properties(["Category:People"]),
    )
    report = rebuild_category_bindings(check_only=True)
    assert report.released == 0
    assert report.created == 0


def test_sort_keys_and_defaults_order_category_members(user):
    """Explicit keys, the default key and the page title order members."""
    create_page(
        title="Zebra",
        main_content="",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Zebra", "aliases": []},
            "categories": ["Category:Animals"],
            "default_sort_key": "zzz",
        },
    )
    create_page(
        title="Aardvark",
        main_content="",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Aardvark", "aliases": []},
            "categories": [{"title": "Category:Animals", "sort_key": "2"}],
        },
    )
    create_page(
        title="Cat",
        main_content="",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Cat", "aliases": []},
            "categories": [{"title": "Category:Animals", "sort_key": "1"}],
            "default_sort_key": "zzz",
        },
    )

    ordered = list(category_members("animals").values_list("sort_key", flat=True))

    assert ordered == ["1", "2", "zzz"]


def test_default_sort_key_applies_to_all_members(user):
    """A page-level default sort key applies when an entry has no explicit key."""
    page = create_page(
        title="Main Page",
        main_content="",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Main Page", "aliases": []},
            "categories": ["Category:People"],
            "default_sort_key": "Main",
        },
    ).value

    binding = page.category_bindings.get(released_at__isnull=True)
    assert binding.sort_key == "Main"


def test_object_and_string_category_entries_mix(user):
    """Both property entry shapes can be used in one page."""
    page = create_page(
        title="Mixed",
        main_content="",
        author=user,
        properties=properties(
            [
                "Category:People",
                {"title": "Category:Stubs", "sort_key": "Mixed"},
            ],
            title="Mixed",
        ),
    ).value

    keys = dict(
        page.category_bindings.filter(released_at__isnull=True).values_list(
            "normalized_title", "sort_key"
        )
    )
    assert keys == {"people": "Mixed", "stubs": "Mixed"}


def test_changing_a_sort_key_releases_the_old_binding(user):
    """Sort key changes are revisioned like display title changes."""
    page = create_page(
        title="Sortable",
        main_content="",
        author=user,
        properties=properties(
            [{"title": "Category:People", "sort_key": "A"}], title="Sortable"
        ),
    ).value
    revid = page.current_revision_id
    assert revid is not None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=revid,
        properties=properties(
            [{"title": "Category:People", "sort_key": "B"}], title="Sortable"
        ),
    )

    assert CategoryBinding.objects.filter(
        page=page,
        normalized_title="people",
        released_at__isnull=False,
        sort_key="A",
    ).exists()
    assert (
        CategoryBinding.objects.get(
            page=page, normalized_title="people", released_at__isnull=True
        ).sort_key
        == "B"
    )


def test_rebuild_detects_sort_key_drift(user):
    """Check mode counts bindings whose effective sort key is stale."""
    page = create_page(
        title="Drifted",
        main_content="",
        author=user,
        properties=properties(["Category:People"], title="Drifted"),
    ).value
    CategoryBinding.objects.filter(page=page).update(sort_key="stale")

    report = rebuild_category_bindings(check_only=True)

    assert report.released == 1
    assert report.created == 1


def test_moving_a_member_updates_its_derived_sort_key(user):
    """A moved page without an explicit sort key re-sorts under its new title."""
    page = create_page(
        title="Zebra",
        main_content="",
        author=user,
        properties=properties(["Category:People"], title="Zebra"),
    ).value
    base_revid = page.current_revision_id
    assert base_revid is not None

    move_page(
        page_id=page.pk,
        new_title="Aardvark",
        author=user,
        base_revid=base_revid,
    )

    binding = CategoryBinding.objects.get(
        page=page, normalized_title="people", released_at__isnull=True
    )
    assert binding.sort_key == "Aardvark"


def test_hidden_category_detects_the_magic_word(user):
    """A category page containing __HIDDENCAT__ is reported as hidden."""
    create_page(
        title="Hidden",
        namespace=14,
        main_content="Maintenance only __HIDDENCAT__",
        author=user,
    )
    create_page(title="Visible", namespace=14, main_content="Ordinary", author=user)

    assert hidden_category_keys({"hidden", "visible", "missing"}) == {"hidden"}


def test_moving_category_updates_member_properties_and_history(user):
    """Moving a category page revises members and preserves binding history."""
    category_page = create_page(
        title="Old Category",
        main_content="",
        author=user,
        namespace=14,
    ).value
    member = create_page(
        title="Category Member",
        main_content="Content",
        author=user,
        properties={
            "schema": 1,
            "titles": {"primary": "Category Member", "aliases": []},
            "categories": ["Category:Old Category"],
        },
    ).value

    category_base_revid = category_page.current_revision_id
    assert category_base_revid is not None
    move_page(
        page_id=category_page.pk,
        new_title="New Category",
        author=user,
        base_revid=category_base_revid,
    )

    member.refresh_from_db()
    member_revision = member.current_revision
    assert member_revision is not None
    properties_content = get_revision_state(member_revision)["properties"]
    assert properties_content.as_json()["categories"] == ["Category:New Category"]
    old_binding = CategoryBinding.objects.get(
        page=member,
        normalized_title="old category",
        released_at__isnull=False,
    )
    assert old_binding.released_revision_id == member.current_revision_id
    assert CategoryBinding.objects.filter(
        page=member,
        normalized_title="new category",
        released_at__isnull=True,
    ).exists()


def test_swapping_category_pages_swaps_member_properties(user):
    """A simultaneous category title swap does not route memberships twice."""
    first_category = create_page(
        title="First Category",
        main_content="",
        author=user,
        namespace=14,
    ).value
    create_page(
        title="Second Category",
        main_content="",
        author=user,
        namespace=14,
    )
    first_member = create_page(
        title="First Member",
        main_content="",
        author=user,
        properties=properties(["Category:First Category"], title="First Member"),
    ).value
    second_member = create_page(
        title="Second Member",
        main_content="",
        author=user,
        properties=properties(["Category:Second Category"], title="Second Member"),
    ).value

    swap_base_revid = first_category.current_revision_id
    assert swap_base_revid is not None
    move_page(
        page_id=first_category.pk,
        new_title="Second Category",
        author=user,
        base_revid=swap_base_revid,
        conflict_policy="swap",
    )

    first_member.refresh_from_db()
    second_member.refresh_from_db()
    first_revision = first_member.current_revision
    second_revision = second_member.current_revision
    assert first_revision is not None
    assert second_revision is not None
    first_properties = get_revision_state(first_revision)["properties"].as_json()
    second_properties = get_revision_state(second_revision)["properties"].as_json()
    assert first_properties["categories"] == ["Category:Second Category"]
    assert second_properties["categories"] == ["Category:First Category"]
