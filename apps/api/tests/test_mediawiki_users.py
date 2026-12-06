"""MediaWiki adapter tests for user and rights actions."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.core.services.pages import create_page, edit_page
from apps.user.services.preferences import get_preferences

pytestmark = pytest.mark.django_db
User = get_user_model()


def _client(user) -> APIClient:
    """Return an authenticated API client."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_userinfo_includes_rights_options_and_editcount(user):
    """meta=userinfo returns the extended profile."""
    create_page(title="Userinfo Page", main_content="x", author=user)
    response = _client(user).get("/api.php", {"action": "query", "meta": "userinfo"})

    info = response.data["query"]["userinfo"]
    assert info["name"] == user.username
    assert info["editcount"] == 1
    assert "edit" in info["rights"]
    assert info["options"]["rc_days"] == 7


def test_options_action_updates_preferences(user):
    """action=options maps MediaWiki option names onto preferences."""
    response = _client(user).post(
        "/api.php",
        {"action": "options", "rc_days": 21, "hidebots": True, "format": "json"},
        format="json",
    )

    assert response.status_code == 200
    preferences = get_preferences(user)
    assert preferences.rc_days == 21
    assert preferences.rc_hide_bots is True


def test_userrights_action_grants_and_revokes(user, plain_user):
    """action=userrights uses the same audited service as the web UI."""
    client = _client(user)
    granted = client.post(
        "/api.php",
        {"action": "userrights", "user": plain_user.username, "add": "sysop", "format": "json"},
        format="json",
    )
    revoked = client.post(
        "/api.php",
        {
            "action": "userrights",
            "user": plain_user.username,
            "remove": "sysop",
            "format": "json",
        },
        format="json",
    )

    assert granted.status_code == 200
    assert revoked.status_code == 200
    assert not plain_user.groups.filter(name="sysop").exists()


def test_block_and_unblock_actions(user, plain_user):
    """action=block and action=unblock use the block services."""
    client = _client(user)
    blocked = client.post(
        "/api.php",
        {
            "action": "block",
            "user": plain_user.username,
            "reason": "testing",
            "format": "json",
        },
        format="json",
    )
    listed = client.get(
        "/api.php",
        {"action": "query", "list": "blocks", "bkusers": plain_user.username},
    )
    unblocked = client.post(
        "/api.php",
        {"action": "unblock", "user": plain_user.username, "format": "json"},
        format="json",
    )

    assert blocked.status_code == 200
    assert listed.data["query"]["blocks"][0]["user"] == plain_user.username
    assert unblocked.data["unblock"]["unblocked"] == 1


def test_usercontribs_and_allusers_filters(user, plain_user):
    """list=usercontribs returns edits and allusers honours augroup."""
    plain_user.groups.add(Group.objects.get(name="user"))
    plain_user.groups.add(Group.objects.get(name="sysop"))
    create_page(title="Contrib MediaWiki", main_content="x", author=plain_user)
    client = _client(user)

    contributions = client.get(
        "/api.php",
        {"action": "query", "list": "usercontribs", "ucuser": plain_user.username},
    )
    users = client.get(
        "/api.php",
        {"action": "query", "list": "allusers", "augroup": "sysop", "auprop": "groups"},
    )

    assert contributions.status_code == 200
    assert contributions.data["query"]["usercontribs"][0]["title"] == "Contrib MediaWiki"
    names = [row["name"] for row in users.data["query"]["allusers"]]
    assert plain_user.username in names


def test_recentchanges_filters_hide_minor(user):
    """rchide=minor excludes minor revisions."""
    page = create_page(title="Filter Page", main_content="one", author=user).value
    assert page.current_revision_id is not None
    edit_page(
        page_id=page.pk,
        author=user,
        base_revid=page.current_revision_id,
        main="two",
        minor=True,
    )
    client = _client(user)
    visible = client.get("/api.php", {"action": "query", "list": "recentchanges"})
    filtered = client.get(
        "/api.php",
        {"action": "query", "list": "recentchanges", "rchide": "minor"},
    )

    assert any(row["minor"] for row in visible.data["query"]["recentchanges"])
    assert all(not row["minor"] for row in filtered.data["query"]["recentchanges"])
