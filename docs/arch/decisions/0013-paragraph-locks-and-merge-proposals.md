# ADR 0013: Paragraph locks and merge proposals

Status: Accepted (2026-11-29)

## Context

Editing is a full-page snapshot with mandatory `base_revid` optimistic concurrency
(ADR 0006): a stale base raises `edit_conflict` and the submitter must redo the edit
by hand. Two editors working on different parts of the same page therefore conflict
even though their changes never touch the same text. Wiki collaboration needs a
paragraph-level editing channel:

1. Editors should be able to claim a paragraph while working on it, so two people do
   not silently rewrite the same paragraph.
2. When a paragraph edit is submitted against a stale base, the system should merge
   it three-way into the current revision at paragraph granularity instead of failing
   outright — and because mechanical merges can produce context duplication
   (重复合并、上下文冲突), the merged result must be reviewable before (or after) it
   takes effect.

## Decision

- **Paragraph locks** (`ParagraphLock`): one active lock per `(page, paragraph_index)`
  (unique constraint, `released_at IS NULL`). Locks anchor to *content*, not time
  alone: a claim requires the page's current `base_revid` and records the paragraph's
  SHA-1. A lock stays valid across page advances while that paragraph's text is
  unchanged; once the content changes the lock is void (enforcement recomputes the
  hash), and expired locks are voided lazily on every read or claim. TTL defaults to
  900s, hard-capped at 3600s. Locks constrain only the paragraph-level edit channel
  (`submit_paragraph_edit`, `apply_merge_proposal`); the full-page `edit_page` channel
  intentionally bypasses them, so a full-page edit always remains possible.
- **Paragraph edits** (`submit_paragraph_edit`): the submitter declares modify/
  delete/insert ops in base coordinates plus `base_revid`. With a current base the
  edit lands immediately. With a stale base the service merges three-way at paragraph
  level. The merge hunks are built directly from the declared ops
  (`hunks_from_ops`), so adjacent independent changes never coalesce into one
  conflict; conflict detection follows GNU diff3 hunk semantics (edge insertions are
  clean, strictly-inside insertions and overlapping ranges conflict).
- **Merge proposals** (`MergeProposal` + `MergeProposalItem`): by default a stale-base
  merge does NOT write a revision. The per-paragraph result (base text, proposed
  text, change type, conflict flag) is stored as a pending proposal for later editors
  to review. With explicit `apply=True` and zero conflicts the merged text lands
  immediately as an auto-merged revision instead.
- **Review**: `decide_merge_proposal` records per-item adopt/reject decisions;
  `apply_merge_proposal` lands the adopted paragraphs as a new revision via
  `create_revision` (so projections, title bindings and the revision chain behave
  like any other edit). Application re-anchors to the page's *current* text at
  apply time: an exact content anchor wins; a missing anchor with intact paragraph
  structure means the paragraph was rewritten in place and the explicit human
  adoption overrides it (reported); a missing anchor with a shrunken paragraph list
  means the paragraph was deleted and the item is skipped (reported, never
  resurrected). A proposal whose items are all rejected resolves to `rejected`;
  proposers may withdraw pending proposals.
- **Scope**: paragraph operations apply to the `main` slot only, and only for textual
  content models (wikitext/text). The `properties` slot is untouched.

## Consequences

- The browser UI at `/paragraphs/{title}` exposes lock claim/release, paragraph
  edit/delete and proposal decide/apply/withdraw; the REST API remains the
  programmatic surface.

- Stale paragraph edits no longer hard-fail with 409; they become reviewable work.
  The classic `edit_page` flow and its `edit_conflict` behavior are unchanged.
- Locks are advisory for the wiki as a whole (full-page edits bypass them) but
  binding within the paragraph channel; this is a documented boundary, not an
  oversight.
- `MergeProposal.applied_revision` links an adopted proposal to the revision that
  implemented it without changing the `Revision` schema; the applying editor is the
  revision author, and the revision comment records the proposal number, overrides
  and skips.
- Paragraph indices are base-revision coordinates; proposals keep `base_text` so
  application re-locates paragraphs by content rather than trusting shifted indices.
- Proposal items intentionally have no unique constraint on
  `(proposal, paragraph_index)`: one multi-paragraph insert op legitimately produces
  several items at the same gap index.

## Rejected alternatives

- **Applying stale merges directly with conflict markers** (MediaWiki edit-conflict
  text): pushes merge resolution back onto the submitter and loses the per-paragraph
  review trail.
- **Proposals as hidden `Revision` rows**: would bend the revision chain
  (lineage, per-page numbering, current pointer invariants) for content that is not
  yet page state.
- **Treating a stale base as fully auto-applied when changes are non-conflicting**:
  rejected as the default because mechanical paragraph merges can duplicate context;
  kept only as the explicit `apply=True` opt-in for clean merges.
- **Index-only paragraph identity without content anchors**: paragraph indices shift
  across revisions; locks and application both verify paragraph text hashes.

## Follow-up work

- A supersede policy that auto-expires pending proposals when later revisions
  rewrite their paragraphs (today proposals stay pending until decided; reviewers
  see the current text drift in the item payloads).
- Paragraph-level diffs for the `properties` slot and non-textual content models.
