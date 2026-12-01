"""End-to-end API tests for paragraph editing, locks and merge proposals."""

import pytest
from rest_framework.test import APIClient

from tests.factories import make_page, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def paragraph_page(user):
    """Create a three-paragraph page owned by the fixture superuser."""
    return make_page(title="API Merge Page", main="A\n\nB\n\nC", author=user)


@pytest.fixture
def second_client(db):
    """Return an API client authenticated as a second superuser."""
    second = make_user(username="erin", superuser=True, is_staff=True)
    client = APIClient()
    client.force_authenticate(user=second)
    return client


def _create_page(api_client, main="A\n\nB\n\nC", title="Paragraph Page"):
    """Create a page through the API and return (page_id, revid)."""
    created = api_client.post(
        "/api/v1/pages/",
        {"title": title, "main": main},
        format="json",
    )
    assert created.status_code == 201
    data = created.data
    return data["id"], data["current_revision"]["revid"]


def test_paragraphs_endpoint_shape(api_client):
    """GET paragraphs returns per-paragraph text, hashes and empty locks."""
    page_id, revid = _create_page(api_client)
    response = api_client.get(f"/api/v1/pages/{page_id}/paragraphs/")
    assert response.status_code == 200
    data = response.data
    assert data["revid"] == revid
    assert data["is_current"] is True
    assert data["pending_proposals"] == 0
    assert [p["paragraph_index"] for p in data["paragraphs"]] == [0, 1, 2]
    assert [p["text"] for p in data["paragraphs"]] == ["A", "B", "C"]
    assert all(len(p["sha1"]) == 40 for p in data["paragraphs"])
    assert all(p["lock"] is None for p in data["paragraphs"])


def test_paragraphs_endpoint_historical_revid(api_client):
    """Querying an older revid returns that revision's paragraphs."""
    page_id, first_revid = _create_page(api_client)
    edited = api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {"base_revid": first_revid, "main": "A2\n\nB\n\nC"},
        format="json",
    )
    assert edited.status_code == 200

    response = api_client.get(f"/api/v1/pages/{page_id}/paragraphs/?revid={first_revid}")
    assert response.status_code == 200
    assert response.data["revid"] == first_revid
    assert response.data["is_current"] is False
    assert [p["text"] for p in response.data["paragraphs"]] == ["A", "B", "C"]


def test_lock_claim_conflict_release_roundtrip(api_client, second_client):
    """Locks claim with 201, conflict with 409, and release with 204."""
    page_id, revid = _create_page(api_client)

    claimed = api_client.post(
        f"/api/v1/pages/{page_id}/paragraphs/lock/",
        {"paragraph_index": 1, "base_revid": revid},
        format="json",
    )
    assert claimed.status_code == 201
    assert claimed.data["paragraph_index"] == 1

    paragraphs = api_client.get(f"/api/v1/pages/{page_id}/paragraphs/").data
    assert paragraphs["paragraphs"][1]["lock"]["holder"] == "alice"

    conflict = second_client.post(
        f"/api/v1/pages/{page_id}/paragraphs/lock/",
        {"paragraph_index": 1, "base_revid": revid},
        format="json",
    )
    assert conflict.status_code == 409
    assert conflict.data["error"]["code"] == "paragraph_locked"

    released = api_client.delete(f"/api/v1/pages/{page_id}/paragraphs/lock/1/")
    assert released.status_code == 204

    reclaimed = second_client.post(
        f"/api/v1/pages/{page_id}/paragraphs/lock/",
        {"paragraph_index": 1, "base_revid": revid},
        format="json",
    )
    assert reclaimed.status_code == 201


def test_lock_claim_requires_current_revid(api_client):
    """Claiming against a stale revid fails with a validation error."""
    page_id, revid = _create_page(api_client)
    edited = api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {"base_revid": revid, "main": "A2\n\nB\n\nC"},
        format="json",
    )
    assert edited.status_code == 200

    stale = api_client.post(
        f"/api/v1/pages/{page_id}/paragraphs/lock/",
        {"paragraph_index": 0, "base_revid": revid},
        format="json",
    )
    assert stale.status_code == 400
    assert stale.data["error"]["code"] == "invalid_content"


def test_edit_paragraphs_fast_path(api_client):
    """A current-base submission lands a revision directly."""
    page_id, revid = _create_page(api_client)
    response = api_client.post(
        f"/api/v1/pages/{page_id}/edit-paragraphs/",
        {"base_revid": revid, "paragraphs": [{"index": 1, "text": "B2"}]},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["result"] == "revision"
    assert response.data["auto_merged"] is False
    assert response.data["revision"]["slots"]["main"]["content"] == "A\n\nB2\n\nC"


def test_edit_paragraphs_stale_creates_proposal_then_review(api_client, second_client):
    """A stale submission becomes a proposal that later editors review."""
    page_id, revid = _create_page(api_client)
    concurrent = api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {"base_revid": revid, "main": "A\n\nB\n\nC2"},
        format="json",
    )
    assert concurrent.status_code == 200

    submitted = second_client.post(
        f"/api/v1/pages/{page_id}/edit-paragraphs/",
        {"base_revid": revid, "paragraphs": [{"index": 0, "text": "A2"}]},
        format="json",
    )
    assert submitted.status_code == 200
    assert submitted.data["result"] == "proposal"
    proposal = submitted.data["proposal"]
    proposal_id = proposal["id"]
    assert proposal["status"] == "pending"
    assert proposal["base_revid"] == revid
    assert len(proposal["items"]) == 1
    item = proposal["items"][0]
    assert item["paragraph_index"] == 0
    assert item["conflict"] is False
    assert item["decision"] == "pending"

    listed = api_client.get(f"/api/v1/pages/{page_id}/merge-proposals/")
    assert listed.status_code == 200
    assert [entry["id"] for entry in listed.data] == [proposal_id]

    detail = api_client.get(f"/api/v1/pages/{page_id}/merge-proposals/{proposal_id}/")
    assert detail.status_code == 200
    assert detail.data["items"][0]["base_text"] == "A"

    decided = api_client.post(
        f"/api/v1/pages/{page_id}/merge-proposals/{proposal_id}/decide/",
        {"items": [{"item_id": item["id"], "decision": "adopted"}]},
        format="json",
    )
    assert decided.status_code == 200
    assert decided.data["items"][0]["decision"] == "adopted"
    assert decided.data["items"][0]["decided_name"] == "alice"

    applied = api_client.post(
        f"/api/v1/pages/{page_id}/merge-proposals/{proposal_id}/apply/",
        {},
        format="json",
    )
    assert applied.status_code == 200
    assert applied.data["applied"] is True
    assert applied.data["revision"]["slots"]["main"]["content"] == "A2\n\nB\n\nC2"
    assert applied.data["proposal"]["status"] == "applied"
    assert applied.data["proposal"]["applied_revid"] == applied.data["revision"]["revid"]


def test_edit_paragraphs_apply_true_auto_merges(api_client, second_client):
    """apply=True with zero conflicts lands the merged text immediately."""
    page_id, revid = _create_page(api_client)
    concurrent = api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {"base_revid": revid, "main": "A\n\nB\n\nC2"},
        format="json",
    )
    assert concurrent.status_code == 200

    submitted = second_client.post(
        f"/api/v1/pages/{page_id}/edit-paragraphs/",
        {
            "base_revid": revid,
            "paragraphs": [{"index": 0, "text": "A2"}],
            "apply": True,
        },
        format="json",
    )
    assert submitted.status_code == 200
    assert submitted.data["result"] == "revision"
    assert submitted.data["auto_merged"] is True
    assert submitted.data["revision"]["slots"]["main"]["content"] == "A2\n\nB\n\nC2"


def test_edit_paragraphs_locked_paragraph_rejected(api_client, second_client):
    """Submitting a change to a foreign-locked paragraph returns 409."""
    page_id, revid = _create_page(api_client)
    claimed = api_client.post(
        f"/api/v1/pages/{page_id}/paragraphs/lock/",
        {"paragraph_index": 1, "base_revid": revid},
        format="json",
    )
    assert claimed.status_code == 201

    blocked = second_client.post(
        f"/api/v1/pages/{page_id}/edit-paragraphs/",
        {"base_revid": revid, "paragraphs": [{"index": 1, "text": "B2"}]},
        format="json",
    )
    assert blocked.status_code == 409
    assert blocked.data["error"]["code"] == "paragraph_locked"
    assert blocked.data["error"]["details"]["locks"][0]["paragraph_index"] == 1


def test_merge_proposal_withdraw(api_client, second_client):
    """The proposer can withdraw a pending proposal."""
    page_id, revid = _create_page(api_client)
    concurrent = api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {"base_revid": revid, "main": "A\n\nB\n\nC2"},
        format="json",
    )
    assert concurrent.status_code == 200

    submitted = second_client.post(
        f"/api/v1/pages/{page_id}/edit-paragraphs/",
        {"base_revid": revid, "paragraphs": [{"index": 0, "text": "A2"}]},
        format="json",
    )
    proposal_id = submitted.data["proposal"]["id"]

    withdrawn = second_client.post(
        f"/api/v1/pages/{page_id}/merge-proposals/{proposal_id}/withdraw/",
        {},
        format="json",
    )
    assert withdrawn.status_code == 200
    assert withdrawn.data["status"] == "withdrawn"

    pending = api_client.get(f"/api/v1/pages/{page_id}/merge-proposals/?status=pending")
    assert pending.status_code == 200
    assert pending.data == []


def test_merge_proposal_of_other_page_is_404(api_client, second_client):
    """A proposal id from another page 404s inside the nested URL scope."""
    page_id, revid = _create_page(api_client)
    other_id, _ = _create_page(api_client, main="X\n\nY", title="Other Page")
    concurrent = api_client.post(
        f"/api/v1/pages/{page_id}/edit",
        {"base_revid": revid, "main": "A\n\nB\n\nC2"},
        format="json",
    )
    assert concurrent.status_code == 200
    submitted = second_client.post(
        f"/api/v1/pages/{page_id}/edit-paragraphs/",
        {"base_revid": revid, "paragraphs": [{"index": 0, "text": "A2"}]},
        format="json",
    )
    proposal_id = submitted.data["proposal"]["id"]

    wrong_page = api_client.get(f"/api/v1/pages/{other_id}/merge-proposals/{proposal_id}/")
    assert wrong_page.status_code == 404
    assert wrong_page.data["error"]["code"] == "merge_proposal_not_found"


def test_anonymous_read_and_lock_denied(paragraph_page):
    """Anonymous users read paragraphs but cannot claim locks."""
    client = APIClient()
    read = client.get(f"/api/v1/pages/{paragraph_page.pk}/paragraphs/")
    assert read.status_code == 200

    claim = client.post(
        f"/api/v1/pages/{paragraph_page.pk}/paragraphs/lock/",
        {
            "paragraph_index": 0,
            "base_revid": paragraph_page.current_revision_id,
        },
        format="json",
    )
    assert claim.status_code == 403


def test_invalid_status_filter_rejected(api_client, paragraph_page):
    """An unknown proposal status filter is a validation error."""
    response = api_client.get(f"/api/v1/pages/{paragraph_page.pk}/merge-proposals/?status=bogus")
    assert response.status_code == 400
