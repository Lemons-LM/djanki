"""API views."""

from .categories import CategoryBindingsView, CategoryMembersView
from .namespaces import NamespacesView
from .pages import (
    PageDetailView,
    PageEditView,
    PageListCreateView,
    PageMoveView,
    PageProtectView,
    PageRestoreView,
    PageRevisionsView,
)
from .paragraphs import (
    PageEditParagraphsView,
    PageMergeProposalApplyView,
    PageMergeProposalDecideView,
    PageMergeProposalDetailView,
    PageMergeProposalListView,
    PageMergeProposalWithdrawView,
    PageParagraphLockReleaseView,
    PageParagraphLockView,
    PageParagraphsView,
)
from .revisions import RevisionDetailView, RevisionDiffView, RevisionSlotsView
from .titles import TitleBindingsView, TitleResolveView
from .users import (
    IpBlocksView,
    LiftBlockView,
    PlaceBlockView,
    UserBlockView,
    UserBlocksView,
    UserUnblockView,
)

__all__ = [
    "CategoryBindingsView",
    "CategoryMembersView",
    "IpBlocksView",
    "LiftBlockView",
    "NamespacesView",
    "PageDetailView",
    "PageEditParagraphsView",
    "PageEditView",
    "PageListCreateView",
    "PageMergeProposalApplyView",
    "PageMergeProposalDecideView",
    "PageMergeProposalDetailView",
    "PageMergeProposalListView",
    "PageMergeProposalWithdrawView",
    "PageMoveView",
    "PageParagraphLockReleaseView",
    "PageParagraphLockView",
    "PageParagraphsView",
    "PageProtectView",
    "PageRestoreView",
    "PageRevisionsView",
    "PlaceBlockView",
    "RevisionDetailView",
    "RevisionDiffView",
    "RevisionSlotsView",
    "TitleBindingsView",
    "TitleResolveView",
    "UserBlockView",
    "UserBlocksView",
    "UserUnblockView",
]
