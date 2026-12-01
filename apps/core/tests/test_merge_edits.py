"""Tests for paragraph edit submission and merge proposal adoption."""

import pytest

from apps.core.constants import MergeDecision, MergeProposalStatus
from apps.core.models.merge_proposal import MergeProposal
from apps.core.models.revision import Revision
from apps.core.exceptions import (
    ContentValidationError,
    InvalidMergeProposalState,
    ParagraphLocked,
    PermissionDenied,
)
from apps.core.services.locks import claim_paragraph_lock
from apps.core.services.pages import edit_page
from apps.core.services.paragraphs import ParagraphOp
from apps.core.services.proposals import (
    ParagraphEditResult,
    apply_merge_proposal,
    decide_merge_proposal,
    submit_paragraph_edit,
    withdraw_merge_proposal,
)
from tests.factories import make_page, make_user

pytestmark = pytest.mark.django_db


def _proposal(result: ParagraphEditResult) -> MergeProposal:
    """Narrow a submit result to its proposal payload."""
    assert result.proposal is not None
    return result.proposal


def _revision(result: ParagraphEditResult) -> Revision:
    """Narrow a submit result to its revision payload."""
    assert result.revision is not None
    return result.revision


@pytest.fixture
def paragraph_page(user):
    """Create a three-paragraph page."""
    return make_page(title="Merge Page", main="A\n\nB\n\nC", author=user)


@pytest.fixture
def second_user(db):
    """Create a second privileged editor."""
    return make_user(username="dave", superuser=True, is_staff=True)


def _advance(page, author, main):
    """Move the page forward with a full-text edit by ``author``."""
    revision = edit_page(
        page_id=page.pk,
        author=author,
        base_revid=page.current_revision_id,
        main=main,
    )
    page.refresh_from_db(fields=["current_revision", "revision_count"])
    return revision


def test_submit_fast_path_lands_revision(paragraph_page, user):
    """With a current base the edit lands immediately as a revision."""
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=user,
        base_revid=paragraph_page.current_revision_id,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    assert result.kind == "revision"
    assert result.auto_merged is False
    paragraph_page.refresh_from_db()
    assert _revision(result).pk == paragraph_page.current_revision_id
    state = _revision(result).slots.select_related("content").get(role="main").content
    assert state.text == "A\n\nB2\n\nC"


def test_submit_stale_base_creates_pending_proposal(paragraph_page, user, second_user):
    """The default for a stale base is a pending merge proposal, not a revision."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC2")

    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=0, text="A2")],
    )
    assert result.kind == "proposal"
    proposal = _proposal(result)
    assert proposal.status == MergeProposalStatus.PENDING
    assert _proposal(result).base_revid == base_revid
    assert _proposal(result).target_revid == paragraph_page.current_revision_id
    proposal_items = list(_proposal(result).items.all())
    assert len(proposal_items) == 1
    assert not proposal_items[0].conflict
    assert proposal_items[0].base_text == "A"
    assert proposal_items[0].proposed_text == "A2"
    # The page itself is untouched.
    paragraph_page.refresh_from_db()
    assert paragraph_page.revision_count == 2


def test_submit_stale_base_conflicting_paragraph_marks_conflict(paragraph_page, user, second_user):
    """Overlapping changes are recorded with conflict=True for review."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB3\n\nC")

    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    proposal_items = list(_proposal(result).items.all())
    assert len(proposal_items) == 1
    assert proposal_items[0].conflict is True


def test_submit_apply_true_without_conflicts_auto_merges(paragraph_page, user, second_user):
    """Explicit apply with zero conflicts lands the merged text immediately."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC2")

    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=0, text="A2")],
        apply=True,
    )
    assert result.kind == "revision"
    assert result.auto_merged is True
    paragraph_page.refresh_from_db()
    assert _revision(result).pk == paragraph_page.current_revision_id
    state = _revision(result).slots.select_related("content").get(role="main").content
    assert state.text == "A2\n\nB\n\nC2"
    assert "auto-merged" in _revision(result).comment


def test_submit_apply_true_with_conflict_falls_back_to_proposal(paragraph_page, user, second_user):
    """apply=True cannot auto-apply conflicting paragraphs."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB3\n\nC")

    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
        apply=True,
    )
    assert result.kind == "proposal"


def test_submit_respects_foreign_locks(paragraph_page, user, second_user):
    """Another editor's lock blocks modify/delete but not insertions."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=second_user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    with pytest.raises(ParagraphLocked):
        submit_paragraph_edit(
            page_id=paragraph_page.pk,
            author=user,
            base_revid=paragraph_page.current_revision_id,
            paragraphs=[ParagraphOp(index=1, text="B2")],
        )
    with pytest.raises(ParagraphLocked):
        submit_paragraph_edit(
            page_id=paragraph_page.pk,
            author=user,
            base_revid=paragraph_page.current_revision_id,
            paragraphs=[ParagraphOp(index=1, deleted=True)],
        )
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=user,
        base_revid=paragraph_page.current_revision_id,
        paragraphs=[ParagraphOp(index=1, text="X", insert=True)],
    )
    assert result.kind == "revision"


def test_submit_allows_own_lock(paragraph_page, user):
    """The lock holder can submit edits to their own locked paragraph."""
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=user,
        base_revid=paragraph_page.current_revision_id,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    assert result.kind == "revision"


def test_submit_noop_change_rejected(paragraph_page, user):
    """Resubmitting identical paragraph text raises instead of creating noise."""
    with pytest.raises(ContentValidationError):
        submit_paragraph_edit(
            page_id=paragraph_page.pk,
            author=user,
            base_revid=paragraph_page.current_revision_id,
            paragraphs=[ParagraphOp(index=1, text="B")],
        )


def test_decide_and_apply_partial_adoption(paragraph_page, user, second_user):
    """Only adopted paragraphs land; rejected ones are left out."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC2")

    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[
            ParagraphOp(index=0, text="A2"),
            ParagraphOp(index=1, text="B2"),
        ],
    )
    proposal = _proposal(result)
    proposal_items = list(proposal.items.order_by("paragraph_index"))
    decide_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        reviewer=user,
        decisions=[
            {"item_id": proposal_items[0].pk, "decision": "adopted"},
            {"item_id": proposal_items[1].pk, "decision": "rejected"},
        ],
    )

    applied = apply_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        applier=user,
    )
    assert applied.skipped_indices == []
    assert applied.overridden_indices == []
    assert applied.proposal.status == MergeProposalStatus.APPLIED
    assert applied.proposal.applied_revision == applied.revision
    state = applied.revision.slots.select_related("content").get(role="main").content
    assert state.text == "A2\n\nB\n\nC2"
    paragraph_page.refresh_from_db()
    assert paragraph_page.current_revision_id == applied.revision.pk


def test_decide_all_rejected_resolves_proposal(paragraph_page, user, second_user):
    """Rejecting every item resolves the proposal to rejected."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC2")

    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=0, text="A2")],
    )
    proposal = _proposal(result)
    proposal_items = list(proposal.items.all())
    decide_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        reviewer=user,
        decisions=[{"item_id": proposal_items[0].pk, "decision": "rejected"}],
    )
    proposal.refresh_from_db()
    assert proposal.status == MergeProposalStatus.REJECTED

    with pytest.raises(InvalidMergeProposalState):
        apply_merge_proposal(
            proposal_id=proposal.pk,
            page_id=paragraph_page.pk,
            applier=user,
        )


def test_apply_skips_paragraph_that_no_longer_exists(paragraph_page, user, second_user):
    """A base paragraph deleted meanwhile is skipped, not resurrected."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    proposal = _proposal(result)
    proposal_items = list(proposal.items.all())
    decide_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        reviewer=user,
        decisions=[{"item_id": proposal_items[0].pk, "decision": "adopted"}],
    )
    # Delete paragraph 1 after the proposal was created.
    _advance(paragraph_page, user, "A\n\nC")

    applied = apply_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        applier=user,
    )
    assert applied.skipped_indices == [1]
    state = applied.revision.slots.select_related("content").get(role="main").content
    assert state.text == "A\n\nC"


def test_apply_overrides_paragraph_changed_since_proposal(paragraph_page, user, second_user):
    """An explicit adoption overrides current text and is reported."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    proposal = _proposal(result)
    proposal_items = list(proposal.items.all())
    decide_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        reviewer=user,
        decisions=[{"item_id": proposal_items[0].pk, "decision": "adopted"}],
    )
    _advance(paragraph_page, user, "A\n\nB rewritten\n\nC")

    applied = apply_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        applier=user,
    )
    assert applied.overridden_indices == [1]
    state = applied.revision.slots.select_related("content").get(role="main").content
    assert state.text == "A\n\nB2\n\nC"


def test_apply_blocked_by_foreign_lock(paragraph_page, user, second_user):
    """Adopted paragraphs under someone else's active lock cannot be applied."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    proposal = _proposal(result)
    proposal_items = list(proposal.items.all())
    decide_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        reviewer=user,
        decisions=[{"item_id": proposal_items[0].pk, "decision": "adopted"}],
    )
    claim_paragraph_lock(
        page_id=paragraph_page.pk,
        holder=user,
        paragraph_index=1,
        base_revid=paragraph_page.current_revision_id,
    )
    with pytest.raises(ParagraphLocked):
        apply_merge_proposal(
            proposal_id=proposal.pk,
            page_id=paragraph_page.pk,
            applier=second_user,
        )


def test_apply_without_adopted_items_rejected(paragraph_page, user, second_user):
    """Applying with zero adopted items is invalid."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    with pytest.raises(InvalidMergeProposalState):
        apply_merge_proposal(
            proposal_id=_proposal(result).pk,
            page_id=paragraph_page.pk,
            applier=second_user,
        )


def test_decide_requires_pending_proposal(paragraph_page, user, second_user):
    """Decisions against a withdrawn proposal are invalid."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    proposal = _proposal(result)
    proposal_items = list(proposal.items.all())
    withdraw_merge_proposal(
        proposal_id=proposal.pk,
        page_id=paragraph_page.pk,
        actor=second_user,
    )
    with pytest.raises(InvalidMergeProposalState):
        decide_merge_proposal(
            proposal_id=proposal.pk,
            page_id=paragraph_page.pk,
            reviewer=user,
            decisions=[{"item_id": proposal_items[0].pk, "decision": "adopted"}],
        )


def test_withdraw_permissions(paragraph_page, user, second_user, plain_user):
    """Proposers and superusers may withdraw; others may not."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=1, text="B2")],
    )
    with pytest.raises(PermissionDenied):
        withdraw_merge_proposal(
            proposal_id=_proposal(result).pk,
            page_id=paragraph_page.pk,
            actor=plain_user,
        )
    proposal = withdraw_merge_proposal(
        proposal_id=_proposal(result).pk,
        page_id=paragraph_page.pk,
        actor=user,  # superuser
    )
    assert proposal.status == MergeProposalStatus.WITHDRAWN


def test_submit_requires_edit_permission(paragraph_page, plain_user):
    """Users without edit permission cannot submit paragraph edits."""
    with pytest.raises(PermissionDenied):
        submit_paragraph_edit(
            page_id=paragraph_page.pk,
            author=plain_user,
            base_revid=paragraph_page.current_revision_id,
            paragraphs=[ParagraphOp(index=0, text="X")],
        )


def test_decide_records_reviewer(paragraph_page, user, second_user):
    """Decisions store who decided and when."""
    base_revid = paragraph_page.current_revision_id
    _advance(paragraph_page, user, "A\n\nB\n\nC updated")
    result = submit_paragraph_edit(
        page_id=paragraph_page.pk,
        author=second_user,
        base_revid=base_revid,
        paragraphs=[ParagraphOp(index=0, text="A2")],
    )
    proposal_items = list(_proposal(result).items.all())
    decide_merge_proposal(
        proposal_id=_proposal(result).pk,
        page_id=paragraph_page.pk,
        reviewer=user,
        decisions=[{"item_id": proposal_items[0].pk, "decision": "adopted"}],
    )
    proposal_items[0].refresh_from_db()
    assert proposal_items[0].decision == MergeDecision.ADOPTED
    assert proposal_items[0].decided_by == user
    assert proposal_items[0].decided_at is not None
