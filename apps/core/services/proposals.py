"""Paragraph edit submission, auto-generated merge proposals, and adoption.

The write path: :func:`submit_paragraph_edit` validates paragraph ops, enforces
paragraph locks, and either lands a revision directly (base revision current) or
computes a paragraph-level three-way merge against the current revision. By
default the merge result is stored as a pending :class:`MergeProposal` for later
editors to review per paragraph (adopt/reject); with ``apply=True`` and no
conflicts the merged text takes effect immediately. :func:`apply_merge_proposal`
lands adopted paragraphs as a new revision via :func:`create_revision`, so
projections, title bindings and the revision chain behave exactly like any other
edit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from common.utils import actor_name
from apps.core.constants import MergeChangeType, MergeDecision, MergeProposalStatus
from apps.core.exceptions import (
    ContentValidationError,
    InvalidMergeProposalState,
    MergeProposalNotFound,
    PageNotFound,
    ParagraphLocked,
    PermissionDenied,
    RevisionNotFound,
    RevisionStateError,
)
from apps.core.models.merge_proposal import MergeProposal, MergeProposalItem
from apps.core.models.content import Content
from apps.core.models.page import Page
from apps.core.models.revision import Revision
from apps.core.permissions import can_reuse_current_content, require
from apps.core.services.content import get_or_create_content
from apps.core.services.locks import locked_paragraph_conflicts
from apps.core.services.pages import TEXTUAL_MAIN_MODELS
from apps.core.services.paragraphs import (
    ParagraphOp,
    apply_paragraph_ops,
    hunks_from_ops,
    paragraph_texts,
    split_paragraph_segments,
    three_way_merge,
)
from apps.core.services.revisions import create_revision, get_revision_state


@dataclass(frozen=True)
class ParagraphEditResult:
    """Outcome of a paragraph-level edit submission."""

    kind: str  # "revision" or "proposal"
    revision: Revision | None = None
    proposal: MergeProposal | None = None
    auto_merged: bool = False


@dataclass(frozen=True)
class ProposalApplyResult:
    """Outcome of applying a merge proposal's adopted paragraphs."""

    proposal: MergeProposal
    revision: Revision
    overridden_indices: list[int] = field(default_factory=list)
    skipped_indices: list[int] = field(default_factory=list)


def _create_revision_with_main(
    *,
    page: Page,
    author,
    current_state: dict[str, Content],
    content_model: str,
    main_text: str,
    comment: str,
    minor: bool,
    bot: bool,
    base_revid: int,
    ip: str | None,
) -> Revision:
    """Land a new revision reusing the current properties slot."""
    main_content, _ = get_or_create_content(content_model, main_text)
    result = create_revision(
        page=page,
        author=author,
        main_content=main_content,
        properties_content=current_state["properties"],
        comment=comment,
        minor=minor,
        bot=bot,
        base_revid=base_revid,
        ip=ip,
    )
    return result.value


def submit_paragraph_edit(
    *,
    page_id: int,
    author,
    base_revid: int,
    paragraphs: list[ParagraphOp],
    comment: str = "",
    minor: bool = False,
    bot: bool = False,
    apply: bool = False,
    ip: str | None = None,
) -> ParagraphEditResult:
    """Submit paragraph-level edits against ``base_revid``.

    The edits are a list of modify/delete/insert paragraph ops in base revision
    coordinates. When ``base_revid`` is the current revision the edit lands
    immediately. Against a stale base the changes are merged three-way into the
    current revision: with ``apply=True`` and zero conflicts the merged text
    takes effect at once (``auto_merged=True``); otherwise — the default — a
    pending merge proposal records the per-paragraph result, including conflicts,
    for later editors to adopt or reject.

    Raises:
        ParagraphLocked: If another editor's active lock covers a submitted
            modify/delete target.
        ContentValidationError: On invalid ops or a merge that changes nothing.
        EditConflict: Never raised — a stale base produces a proposal instead.
    """
    if base_revid is None:
        raise ContentValidationError("base_revid is required")
    if not paragraphs:
        raise ContentValidationError("At least one paragraph change is required")

    with transaction.atomic():
        try:
            page = Page.objects.select_for_update().get(pk=page_id)
        except Page.DoesNotExist as exc:
            raise PageNotFound(details={"page_id": page_id}) from exc

        require(author, "edit", page)
        if page.is_deleted or page.is_suppressed:
            raise PermissionDenied("Cannot edit a deleted or suppressed page")
        if not can_reuse_current_content(author, page):
            raise PermissionDenied("Cannot edit a page whose current revision is suppressed")
        if page.current_revision_id is None:
            raise RevisionStateError("The page has no current revision")
        current_revision = page.current_revision
        if current_revision is None:
            raise RevisionStateError("The page has no current revision")

        current_state = get_revision_state(current_revision)
        current_content = current_state["main"]
        if current_content.content_model not in TEXTUAL_MAIN_MODELS:
            raise ContentValidationError(
                "Paragraph edits require a textual main slot",
                details={"content_model": current_content.content_model},
            )

        try:
            base_revision = Revision.objects.get(pk=base_revid, page=page)
        except Revision.DoesNotExist as exc:
            raise RevisionNotFound(details={"revid": base_revid, "page_id": page.pk}) from exc

        # Locks anchor the current paragraph content; modifications and deletions
        # of locked paragraphs are rejected, insertions are not.
        conflict_indices = [op.index for op in paragraphs if not op.insert]
        lock_conflicts = locked_paragraph_conflicts(
            page=page,
            actor=author,
            paragraph_indices=conflict_indices,
        )
        if lock_conflicts:
            raise ParagraphLocked(
                details={
                    "page_id": page.pk,
                    "current_revid": current_revision.pk,
                    "locks": lock_conflicts,
                }
            )

        current_text = current_content.text
        if base_revision.pk == current_revision.pk:
            base_text = current_text
        else:
            base_text = get_revision_state(base_revision)["main"].text
        paragraphs = _normalize_ops(paragraphs)
        paragraphs = _drop_noop_ops(base_text, paragraphs)
        if not paragraphs:
            raise ContentValidationError(
                "The submitted paragraphs produce no text change against the base revision"
            )
        ours_text = apply_paragraph_ops(base_text, paragraphs)

        if base_revision.pk == current_revision.pk:
            revision = _create_revision_with_main(
                page=page,
                author=author,
                current_state=current_state,
                content_model=current_content.content_model,
                main_text=ours_text,
                comment=comment,
                minor=minor,
                bot=bot,
                base_revid=base_revid,
                ip=ip,
            )
            return ParagraphEditResult(kind="revision", revision=revision)

        merge_result = three_way_merge(
            base_text=base_text,
            ours_text=ours_text,
            theirs_text=current_text,
            ours_hunks=hunks_from_ops(paragraphs),
        )
        if not merge_result.items:
            raise ContentValidationError(
                "The submitted paragraphs produce no text change against the base revision"
            )
        has_conflicts = any(item.conflict for item in merge_result.items)

        if apply and not has_conflicts:
            note = (
                f"{comment} "
                f"[auto-merged paragraphs from r{base_revision.pk} into "
                f"r{current_revision.pk}]"
            ).strip()
            revision = _create_revision_with_main(
                page=page,
                author=author,
                current_state=current_state,
                content_model=current_content.content_model,
                main_text=merge_result.merged_text,
                comment=note,
                minor=minor,
                bot=bot,
                base_revid=current_revision.pk,
                ip=ip,
            )
            return ParagraphEditResult(
                kind="revision",
                revision=revision,
                auto_merged=True,
            )

        proposal = MergeProposal.objects.create(
            page=page,
            proposer=author,
            proposer_name=actor_name(author),
            proposer_ip=ip,
            base_revid=base_revision.pk,
            target_revid=current_revision.pk,
            comment=comment,
        )
        MergeProposalItem.objects.bulk_create(
            [
                MergeProposalItem(
                    proposal=proposal,
                    paragraph_index=item.paragraph_index,
                    change_type=item.change_type,
                    conflict=item.conflict,
                    base_text=item.base_text,
                    proposed_text=item.proposed_text,
                )
                for item in merge_result.items
            ]
        )
        return ParagraphEditResult(kind="proposal", proposal=proposal)


def _normalize_ops(paragraphs: list[ParagraphOp]) -> list[ParagraphOp]:
    """Normalize ops before validation: clearing a paragraph counts as deleting it."""
    return [
        (
            ParagraphOp(index=op.index, text=op.text, deleted=True, insert=False)
            if not op.insert and not op.deleted and op.text == ""
            else op
        )
        for op in paragraphs
    ]


def _drop_noop_ops(base_text: str, paragraphs: list[ParagraphOp]) -> list[ParagraphOp]:
    """Drop ops that do not change their target paragraph (e.g. rewriting same text)."""
    if not paragraphs:
        return paragraphs
    base_texts = paragraph_texts(base_text)
    kept: list[ParagraphOp] = []
    for op in paragraphs:
        if op.insert:
            if (op.text or "").strip() == "":
                continue
        elif not op.deleted and 0 <= op.index < len(base_texts) and op.text == base_texts[op.index]:
            continue
        kept.append(op)
    return kept


def _get_proposal_locked(proposal_id: int, page_id: int | None = None) -> MergeProposal:
    """Fetch a proposal for write with its page, or raise the domain 404.

    With ``page_id`` set, a proposal on a different page also raises 404 so the
    nested URL scope cannot leak other pages' proposals.
    """
    try:
        proposal = (
            MergeProposal.objects.select_for_update().select_related("page").get(pk=proposal_id)
        )
    except MergeProposal.DoesNotExist as exc:
        raise MergeProposalNotFound(details={"proposal_id": proposal_id}) from exc
    if page_id is not None and proposal.page_id != page_id:
        raise MergeProposalNotFound(details={"proposal_id": proposal_id})
    return proposal


def get_merge_proposal(proposal_id: int, page_id: int | None = None) -> MergeProposal:
    """Fetch a proposal for reading, or raise the domain 404.

    With ``page_id`` set, a proposal on a different page also raises 404.
    """
    try:
        proposal = MergeProposal.objects.select_related("page").get(pk=proposal_id)
    except MergeProposal.DoesNotExist as exc:
        raise MergeProposalNotFound(details={"proposal_id": proposal_id}) from exc
    if page_id is not None and proposal.page_id != page_id:
        raise MergeProposalNotFound(details={"proposal_id": proposal_id})
    return proposal


def get_page_merge_proposals(page: Page, status: str | None = None):
    """Return a page's merge proposals, newest first, optionally filtered."""
    queryset = page.merge_proposals.prefetch_related("items").order_by("-created_at")
    if status is not None:
        queryset = queryset.filter(status=status)
    return queryset


def decide_merge_proposal(
    *,
    proposal_id: int,
    page_id: int,
    reviewer,
    decisions: list[dict],
) -> MergeProposal:
    """Record per-paragraph adopt/reject decisions on a pending proposal.

    ``decisions`` entries carry ``{"item_id": int, "decision": "adopted" |
    "rejected"}``. When every item is decided and none was adopted the proposal
    resolves itself to ``rejected``.
    """
    with transaction.atomic():
        proposal = _get_proposal_locked(proposal_id, page_id)
        require(reviewer, "edit", proposal.page)
        if proposal.status != MergeProposalStatus.PENDING:
            raise InvalidMergeProposalState(
                details={"proposal_id": proposal.pk, "status": proposal.status}
            )

        items = {item.pk: item for item in proposal.items.all()}
        if not items:
            raise InvalidMergeProposalState(
                details={"proposal_id": proposal.pk, "reason": "proposal_has_no_items"}
            )
        now = timezone.now()
        decided_name = actor_name(reviewer)
        for entry in decisions:
            item = items.get(entry["item_id"])
            if item is None:
                raise ContentValidationError(
                    "Decision references an unknown proposal item",
                    details={"item_id": entry["item_id"]},
                )
            if item.decision != MergeDecision.PENDING:
                raise InvalidMergeProposalState(
                    details={"item_id": item.pk, "decision": item.decision}
                )
            item.decision = entry["decision"]
            item.decided_by = reviewer
            item.decided_name = decided_name
            item.decided_at = now
        MergeProposalItem.objects.bulk_update(
            list(items.values()),
            ["decision", "decided_by", "decided_name", "decided_at"],
        )

        decided = list(items.values())
        if all(item.decision == MergeDecision.REJECTED for item in decided):
            proposal.status = MergeProposalStatus.REJECTED
            proposal.decided_at = now
            proposal.save(update_fields=["status", "decided_at", "updated_at"])
        return proposal


def _locate_paragraph(rows: list[list[str]], index: int, base_text: str) -> int | None:
    """Find the row matching a proposal item's base paragraph near ``index``.

    Content anchors beat positions: the exact base text is preferred at the
    recorded index, otherwise the closest match in the current list wins. Returns
    ``None`` when the base paragraph no longer exists anywhere.
    """
    if 0 <= index < len(rows) and rows[index][1] == base_text:
        return index
    best: int | None = None
    best_distance: int | None = None
    for i, row in enumerate(rows):
        if row[1] != base_text:
            continue
        distance = abs(i - index)
        if best_distance is None or distance < best_distance:
            best = i
            best_distance = distance
    return best


def _normalize_junctions(rows: list[list[str]]) -> str:
    """Join rows with the shared separator normalization for landed text."""
    for i, row in enumerate(rows):
        if i == len(rows) - 1:
            row[2] = ""
        elif row[2] == "":
            row[2] = "\n\n"
    return "".join(prefix + text + separator for prefix, text, separator in rows)


def apply_merge_proposal(
    *,
    proposal_id: int,
    page_id: int,
    applier,
    comment: str = "",
    ip: str | None = None,
) -> ProposalApplyResult:
    """Land the adopted paragraphs of a pending proposal as a new revision.

    Adopted paragraphs are applied onto the page's current text at application
    time (not the proposal's target), located by content anchor. A base paragraph
    that was meanwhile rewritten is overridden — an explicit human adoption wins
    — and reported; a base paragraph that no longer exists is skipped and
    reported rather than silently resurrected.
    """
    with transaction.atomic():
        proposal = _get_proposal_locked(proposal_id, page_id)
        require(applier, "edit", proposal.page)
        if proposal.status != MergeProposalStatus.PENDING:
            raise InvalidMergeProposalState(
                details={"proposal_id": proposal.pk, "status": proposal.status}
            )
        adopted = [
            item
            for item in proposal.items.order_by("paragraph_index")
            if item.decision == MergeDecision.ADOPTED
        ]
        if not adopted:
            raise InvalidMergeProposalState(
                details={"proposal_id": proposal.pk, "reason": "no_adopted_paragraphs"}
            )

        try:
            page = Page.objects.select_for_update().get(pk=proposal.page_id)
        except Page.DoesNotExist as exc:
            raise PageNotFound(details={"page_id": proposal.page_id}) from exc
        if page.is_deleted or page.is_suppressed:
            raise PermissionDenied("Cannot edit a deleted or suppressed page")
        if not can_reuse_current_content(applier, page):
            raise PermissionDenied("Cannot edit a page whose current revision is suppressed")
        if page.current_revision_id is None:
            raise RevisionStateError("The page has no current revision")
        current_revision = page.current_revision
        if current_revision is None:
            raise RevisionStateError("The page has no current revision")
        current_state = get_revision_state(current_revision)
        current_content = current_state["main"]
        if current_content.content_model not in TEXTUAL_MAIN_MODELS:
            raise ContentValidationError(
                "Paragraph application requires a textual main slot",
                details={"content_model": current_content.content_model},
            )

        conflict_indices = [
            item.paragraph_index for item in adopted if item.change_type != MergeChangeType.INSERTED
        ]
        lock_conflicts = locked_paragraph_conflicts(
            page=page,
            actor=applier,
            paragraph_indices=conflict_indices,
        )
        if lock_conflicts:
            raise ParagraphLocked(
                details={
                    "page_id": page.pk,
                    "current_revid": page.current_revision_id,
                    "locks": lock_conflicts,
                }
            )

        rows: list[list[str]] = [
            [segment.prefix, segment.text, segment.separator]
            for segment in split_paragraph_segments(current_content.text)
        ]
        # Structure signal: when the paragraph list shrank since the base revision
        # (someone deleted paragraphs), missing anchors mean "gone" — skip. When
        # the structure is intact, a missing anchor means the paragraph was
        # rewritten in place and the explicit adoption overrides it.
        base_revision = Revision.objects.get(pk=proposal.base_revid, page=page)
        base_count = len(split_paragraph_segments(get_revision_state(base_revision)["main"].text))
        overridden: list[int] = []
        skipped: list[int] = []

        # Highest index first so earlier paragraph positions stay stable.
        for item in sorted(adopted, key=lambda entry: entry.paragraph_index, reverse=True):
            index = item.paragraph_index
            if item.change_type == MergeChangeType.INSERTED:
                position = min(index, len(rows))
                rows.insert(position, ["", item.proposed_text or "", "\n\n"])
                continue
            target = _locate_paragraph(rows, index, item.base_text)
            if target is None:
                if len(rows) >= base_count and 0 <= index < len(rows):
                    # The paragraph was rewritten since the proposal; the explicit
                    # adoption overrides the current text and is reported.
                    overridden.append(index)
                    target = index
                else:
                    skipped.append(index)
                    continue
            if item.change_type == MergeChangeType.DELETED:
                del rows[target]
            else:
                rows[target][1] = item.proposed_text or ""

        merged_text = _normalize_junctions(rows)
        applied_count = len(adopted) - len(skipped)
        notes = [f"Adopted {applied_count} paragraph(s) from merge proposal #{proposal.pk}"]
        if overridden:
            notes.append(f"overrode current text at paragraph(s) {sorted(set(overridden))}")
        if skipped:
            notes.append(f"skipped missing paragraph(s) {sorted(set(skipped))}")
        note = (comment + " " if comment else "") + " ".join(f"[{note}]" for note in notes)

        revision = _create_revision_with_main(
            page=page,
            author=applier,
            current_state=current_state,
            content_model=current_content.content_model,
            main_text=merged_text,
            comment=note[:255],
            minor=False,
            bot=False,
            base_revid=page.current_revision_id,
            ip=ip,
        )
        proposal.status = MergeProposalStatus.APPLIED
        proposal.applied_revision = revision
        proposal.decided_at = proposal.decided_at or timezone.now()
        proposal.save(update_fields=["status", "applied_revision", "decided_at", "updated_at"])
        return ProposalApplyResult(
            proposal=proposal,
            revision=revision,
            overridden_indices=sorted(set(overridden)),
            skipped_indices=sorted(set(skipped)),
        )


def withdraw_merge_proposal(*, proposal_id: int, page_id: int, actor) -> MergeProposal:
    """Withdraw a pending proposal; proposers (and superusers) only."""
    with transaction.atomic():
        proposal = _get_proposal_locked(proposal_id, page_id)
        if proposal.proposer_id != actor.pk and not getattr(actor, "is_superuser", False):
            raise PermissionDenied("Only the proposer may withdraw a merge proposal")
        if proposal.status != MergeProposalStatus.PENDING:
            raise InvalidMergeProposalState(
                details={"proposal_id": proposal.pk, "status": proposal.status}
            )
        proposal.status = MergeProposalStatus.WITHDRAWN
        proposal.decided_at = timezone.now()
        proposal.save(update_fields=["status", "decided_at", "updated_at"])
        return proposal
