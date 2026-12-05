"""Paragraph editing, locking and merge-proposal API views."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.permissions import CanReadPage
from apps.api.serializers import (
    ApplyProposalSerializer,
    ClaimParagraphLockSerializer,
    DecideProposalSerializer,
    EditParagraphsSerializer,
    MergeProposalSerializer,
    ParagraphLockSerializer,
    ParagraphSerializer,
)
from apps.api.serializers.revisions import RevisionSerializer
from apps.core.constants import MergeProposalStatus
from apps.core.exceptions import RevisionNotFound, RevisionStateError
from apps.core.permissions import can_review_suppressed
from apps.core.selectors import get_page_for_read
from apps.core.services.locks import (
    active_paragraph_locks,
    claim_paragraph_lock,
    release_paragraph_lock,
)
from apps.core.services.paragraphs import (
    ParagraphOp,
    paragraph_sha1,
    split_paragraph_segments,
)
from apps.core.services.proposals import (
    apply_merge_proposal,
    decide_merge_proposal,
    get_merge_proposal,
    get_page_merge_proposals,
    submit_paragraph_edit,
    withdraw_merge_proposal,
)
from apps.core.services.revisions import get_revision_state, resolve_revision


def _client_ip(request) -> str | None:
    """Return the request's client IP when available."""
    return request.META.get("REMOTE_ADDR")


class PageParagraphsView(APIView):
    """List a revision's paragraphs with their lock state."""

    permission_classes = [CanReadPage]
    serializer_class = ParagraphSerializer

    @extend_schema(operation_id="api_page_paragraphs", responses=ParagraphSerializer(many=True))
    def get(self, request, page_id: int):
        """Return the paragraphs of the current (or ``?revid=``) revision."""
        page = get_page_for_read(page_id)
        self.check_object_permissions(request, page)

        revid_param = request.query_params.get("revid")
        if revid_param is not None:
            revision = resolve_revision(revid_param)
            if revision.page_id != page.pk:
                raise RevisionNotFound(details={"revid": revid_param, "page_id": page.pk})
            if revision.suppressed and not can_review_suppressed(request.user):
                raise RevisionNotFound(details={"revid": revid_param, "page_id": page.pk})
            is_current = revision.pk == page.current_revision_id
        else:
            if page.current_revision is None:
                raise RevisionStateError("The page has no current revision")
            revision = page.current_revision
            is_current = True

        state = get_revision_state(revision)
        segments = split_paragraph_segments(state["main"].text)
        locks = (
            {lock.paragraph_index: lock for lock in active_paragraph_locks(page)}
            if is_current
            else {}
        )

        paragraphs = []
        for segment in segments:
            lock = locks.get(segment.index)
            paragraphs.append(
                {
                    "paragraph_index": segment.index,
                    "text": segment.text,
                    "sha1": paragraph_sha1(segment.text),
                    "lock": (ParagraphLockSerializer(lock).data if lock is not None else None),
                }
            )
        pending_count = (
            page.merge_proposals.filter(status=MergeProposalStatus.PENDING).count()
            if is_current
            else 0
        )
        return Response(
            {
                "page_id": page.pk,
                "revid": revision.pk,
                "slug": revision.slug,
                "content_model": state["main"].content_model,
                "is_current": is_current,
                "pending_proposals": pending_count,
                "paragraphs": paragraphs,
            }
        )


class PageParagraphLockView(APIView):
    """Claim an exclusive editing lock on one paragraph."""

    serializer_class = ClaimParagraphLockSerializer

    def post(self, request, page_id: int):
        """Anchor a lock to the current revision's paragraph content."""
        serializer = ClaimParagraphLockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        lock = claim_paragraph_lock(
            page_id=page_id,
            holder=request.user,
            paragraph_index=data["paragraph_index"],
            base_revid=data["base_revid"],
            ttl_seconds=data.get("ttl_seconds"),
            ip=_client_ip(request),
        )
        return Response(ParagraphLockSerializer(lock).data, status=status.HTTP_201_CREATED)


class PageParagraphLockReleaseView(APIView):
    """Release the caller's lock on one paragraph."""

    def delete(self, request, page_id: int, paragraph_index: int):
        """Release the lock; holders (and superusers) only."""
        release_paragraph_lock(
            page_id=page_id,
            holder=request.user,
            paragraph_index=paragraph_index,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PageEditParagraphsView(APIView):
    """Submit paragraph-level edits with automatic merge handling."""

    serializer_class = EditParagraphsSerializer

    def post(self, request, page_id: int):
        """Land a revision directly, or record a pending merge proposal."""
        serializer = EditParagraphsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        ops = [
            ParagraphOp(
                index=op["index"],
                text=op.get("text"),
                deleted=op.get("deleted", False),
                insert=op.get("insert", False),
            )
            for op in data["paragraphs"]
        ]
        result = submit_paragraph_edit(
            page_id=page_id,
            author=request.user,
            base_revid=data["base_revid"],
            paragraphs=ops,
            comment=data.get("comment", ""),
            minor=data.get("minor", False),
            bot=data.get("bot", False),
            apply=data.get("apply", False),
            ip=_client_ip(request),
        )
        if result.kind == "revision":
            return Response(
                {
                    "result": "revision",
                    "auto_merged": result.auto_merged,
                    "revision": RevisionSerializer(result.revision).data,
                }
            )
        return Response(
            {
                "result": "proposal",
                "proposal": MergeProposalSerializer(result.proposal).data,
            }
        )


class PageMergeProposalListView(APIView):
    """List a page's auto-generated merge proposals."""

    permission_classes = [CanReadPage]
    serializer_class = MergeProposalSerializer

    def get(self, request, page_id: int):
        """Return proposals newest first, optionally filtered by status."""
        page = get_page_for_read(page_id)
        self.check_object_permissions(request, page)
        proposal_status = request.query_params.get("status")
        if proposal_status is not None and proposal_status not in MergeProposalStatus.values:
            raise ValidationError(
                {"status": f"Must be one of: {', '.join(MergeProposalStatus.values)}"}
            )
        proposals = get_page_merge_proposals(page, proposal_status)
        return Response(MergeProposalSerializer(proposals, many=True).data)


class PageMergeProposalDetailView(APIView):
    """Read one merge proposal with its per-paragraph review state."""

    permission_classes = [CanReadPage]
    serializer_class = MergeProposalSerializer

    def get(self, request, page_id: int, proposal_id: int):
        """Return the proposal detail."""
        page = get_page_for_read(page_id)
        self.check_object_permissions(request, page)
        proposal = get_merge_proposal(proposal_id, page_id=page.pk)
        return Response(MergeProposalSerializer(proposal).data)


class PageMergeProposalDecideView(APIView):
    """Review a merge proposal's paragraphs (adopt/reject)."""

    serializer_class = DecideProposalSerializer

    def post(self, request, page_id: int, proposal_id: int):
        """Record per-paragraph decisions."""
        serializer = DecideProposalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        proposal = decide_merge_proposal(
            proposal_id=proposal_id,
            page_id=page_id,
            reviewer=request.user,
            decisions=serializer.validated_data["items"],
        )
        return Response(MergeProposalSerializer(proposal).data)


class PageMergeProposalApplyView(APIView):
    """Apply a merge proposal's adopted paragraphs as a new revision."""

    serializer_class = ApplyProposalSerializer

    def post(self, request, page_id: int, proposal_id: int):
        """Land the adopted paragraphs; overrides and skips are reported."""
        serializer = ApplyProposalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = apply_merge_proposal(
            proposal_id=proposal_id,
            page_id=page_id,
            applier=request.user,
            comment=serializer.validated_data.get("comment", ""),
            ip=_client_ip(request),
        )
        return Response(
            {
                "applied": True,
                "overridden_indices": result.overridden_indices,
                "skipped_indices": result.skipped_indices,
                "revision": RevisionSerializer(result.revision).data,
                "proposal": MergeProposalSerializer(result.proposal).data,
            }
        )


class PageMergeProposalWithdrawView(APIView):
    """Withdraw a pending merge proposal."""

    def post(self, request, page_id: int, proposal_id: int):
        """Mark the proposal withdrawn; proposers (and superusers) only."""
        proposal = withdraw_merge_proposal(
            proposal_id=proposal_id,
            page_id=page_id,
            actor=request.user,
        )
        return Response(MergeProposalSerializer(proposal).data)
