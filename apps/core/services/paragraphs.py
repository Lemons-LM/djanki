"""Paragraph segmentation and paragraph-level three-way merging.

Pure text functions with no database access: the splitter cuts canonical main-slot
text into losslessly reassemblable paragraph segments, and :func:`three_way_merge`
combines a submitter's paragraph edits with concurrent changes using diff3 hunk
semantics at paragraph granularity — independent changes merge automatically,
overlapping changes become conflict items while the preview keeps the current
revision's paragraphs.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from dataclasses import dataclass

from apps.core.constants import MergeChangeType
from apps.core.exceptions import ContentValidationError
from apps.core.services.content import content_sha1

# A heading line (== Title ==) always starts a new paragraph block.
_HEADING_RE = re.compile(r"^(={2,}).+\1[ \t]*$")


@dataclass(frozen=True)
class ParagraphSegment:
    """One paragraph block with the exact text surrounding it.

    ``prefix`` holds blank lines before the body (only ever non-empty for the very
    first segment) and ``separator`` the exact run following it (``""`` for the
    final segment), so ``prefix + text + separator`` concatenation rebuilds the
    original text byte for byte.
    """

    index: int
    prefix: str = ""
    text: str = ""
    separator: str = ""


@dataclass(frozen=True)
class ParagraphOp:
    """A single paragraph edit: modify, delete or insert at a base index."""

    index: int
    text: str | None = None
    deleted: bool = False
    insert: bool = False


@dataclass(frozen=True)
class MergeItem:
    """One submitter paragraph change relative to the base revision.

    ``paragraph_index`` is the paragraph's position in base coordinates (the gap
    position for insertions), and ``conflict`` marks changes that overlapped
    concurrent edits by another editor.
    """

    paragraph_index: int
    change_type: str
    conflict: bool
    base_text: str
    proposed_text: str | None


@dataclass(frozen=True)
class ParagraphMergeResult:
    """The three-way merge output: merged preview text and per-paragraph items."""

    merged_text: str
    items: list[MergeItem]


@dataclass(frozen=True)
class _Hunk:
    """One side's diff hunk in base paragraph coordinates.

    ``rows`` are the ``(prefix, text, separator)`` replacement rows taken from
    the side's own segment layout; the hunk replaces base paragraphs
    ``[start, end)`` (``start == end`` marks a pure insertion at the gap).
    """

    start: int
    end: int
    rows: tuple[tuple[str, str, str], ...]

    @property
    def texts(self) -> list[str]:
        """Return the bare paragraph texts of the replacement rows."""
        return [row[1] for row in self.rows]


def split_paragraph_segments(text: str) -> list[ParagraphSegment]:
    """Split canonical text into paragraph segments with exact separators.

    Blocks are separated by blank-line runs; a heading line starts a new block.
    Leading and trailing blank lines survive as ``prefix``/``separator`` so
    :func:`join_segments` rebuilds the input byte for byte. Empty text produces
    no segments.
    """
    if text == "":
        return []
    lines = text.split("\n")
    segments: list[ParagraphSegment] = []
    body_lines: list[str] = []
    prefix = ""
    total = len(lines)
    i = 0
    while i < total:
        line = lines[i]
        if line.strip() == "":
            # Consume the whole blank-line run; count the newlines it spans. The
            # boundaries only exist when a body line precedes (i > 0) and a line
            # follows (j < total): ``split("\n")`` drops the final terminator.
            j = i
            while j < total and lines[j].strip() == "":
                j += 1
            separator = "\n" * ((1 if i > 0 else 0) + (j - i) - (1 if j == total else 0))
            if body_lines:
                segments.append(
                    ParagraphSegment(len(segments), prefix, "\n".join(body_lines), separator)
                )
                body_lines = []
                prefix = ""
            else:
                prefix += separator
            i = j
            continue
        if _HEADING_RE.match(line) and body_lines:
            segments.append(ParagraphSegment(len(segments), prefix, "\n".join(body_lines), "\n"))
            body_lines = [line]
            prefix = ""
            i += 1
            continue
        body_lines.append(line)
        i += 1
    if body_lines:
        segments.append(ParagraphSegment(len(segments), prefix, "\n".join(body_lines), ""))
    elif prefix:
        # Whitespace-only text: keep it as one empty segment so joins stay lossless.
        segments.append(ParagraphSegment(0, prefix, "", ""))
    return segments


def join_segments(segments: list[ParagraphSegment]) -> str:
    """Rebuild canonical text from segments, byte for byte when unmodified."""
    return "".join(segment.prefix + segment.text + segment.separator for segment in segments)


def paragraph_texts(text: str) -> list[str]:
    """Return the bare paragraph texts of canonical text."""
    return [segment.text for segment in split_paragraph_segments(text)]


def paragraph_sha1(text: str) -> str:
    """Return the content hash used to anchor locks and merge items."""
    return content_sha1(text)


def apply_paragraph_ops(base_text: str, ops: list[ParagraphOp]) -> str:
    """Rebuild text from ``base_text`` with modify/delete/insert ops applied.

    All op indices refer to the base paragraph numbering; ops are validated
    against duplicates and range, then applied in descending index order so
    earlier positions stay stable. Result text is junction-normalized (see
    :func:`_normalize_rows`).
    """
    seen: set[int] = set()
    for op in ops:
        if op.index in seen:
            raise ContentValidationError(
                "Duplicate paragraph index in edit", details={"index": op.index}
            )
        seen.add(op.index)
        if op.insert:
            if op.text is None:
                raise ContentValidationError(
                    "Inserted paragraphs require text", details={"index": op.index}
                )
        elif op.deleted:
            if op.text is not None:
                raise ContentValidationError(
                    "Deleted paragraphs cannot carry text", details={"index": op.index}
                )
        elif op.text is None:
            raise ContentValidationError(
                "Paragraph modifications require text", details={"index": op.index}
            )

    segments = split_paragraph_segments(base_text)
    rows: list[list[str]] = [
        [segment.prefix, segment.text, segment.separator] for segment in segments
    ]
    if not ops:
        return join_segments(segments)

    for op in sorted(ops, key=lambda item: item.index, reverse=True):
        if op.insert:
            if op.index > len(rows):
                raise ContentValidationError(
                    "Paragraph index out of range", details={"index": op.index}
                )
            rows.insert(op.index, ["", op.text or "", "\n\n"])
            continue
        if op.index >= len(rows):
            raise ContentValidationError(
                "Paragraph index out of range", details={"index": op.index}
            )
        if op.deleted:
            del rows[op.index]
        else:
            rows[op.index][1] = op.text or ""
    return _normalize_rows(rows)


def three_way_merge(
    base_text: str,
    ours_text: str,
    theirs_text: str,
    ours_hunks: list[_Hunk] | None = None,
) -> ParagraphMergeResult:
    """Merge submitter paragraph edits into the current revision at paragraph level.

    ``base`` is the text the submitter edited from, ``ours`` their rebuilt text and
    ``theirs`` the current revision text. Independent hunks merge automatically
    (diff3 hunk semantics); overlapping hunks are recorded as conflict items while
    the merged preview keeps the current revision's paragraphs. Items are always
    reported from the submitter's perspective in base coordinates.

    ``ours_hunks`` lets callers supply the submitter's declared changes directly
    (see :func:`hunks_from_ops`) instead of re-diffing ``ours_text``; declared
    hunks keep adjacent ops independent, so e.g. an inserted paragraph next to a
    modified one only conflicts when it truly overlaps a concurrent change.
    """
    base = split_paragraph_segments(base_text)
    ours = split_paragraph_segments(ours_text)
    theirs = split_paragraph_segments(theirs_text)
    base_texts = [segment.text for segment in base]

    if ours_hunks is None:
        ours_hunks = _hunks_from_opcodes(
            difflib.SequenceMatcher(
                None,
                base_texts,
                [segment.text for segment in ours],
                autojunk=False,
            ).get_opcodes(),
            ours,
        )
    theirs_hunks = _hunks_from_opcodes(
        difflib.SequenceMatcher(
            None,
            base_texts,
            [segment.text for segment in theirs],
            autojunk=False,
        ).get_opcodes(),
        theirs,
    )

    merged: list[list[str]] = []
    items: list[MergeItem] = []
    total = len(base_texts)

    def emit_base(lo: int, hi: int) -> None:
        """Append untouched base paragraphs ``[lo, hi)`` to the merged list."""
        for i in range(lo, hi):
            segment = base[i]
            merged.append([segment.prefix, segment.text, segment.separator])

    def emit_rows(rows: tuple[tuple[str, str, str], ...]) -> None:
        """Append a hunk's replacement rows to the merged list."""
        for prefix, text, separator in rows:
            merged.append([prefix, text, separator])

    def items_for(hunk: _Hunk, conflict: bool) -> list[MergeItem]:
        """Build per-paragraph items for one of our hunks."""
        return _items_from_chunks(
            hunk.start,
            base_texts[hunk.start : hunk.end],
            hunk.texts,
            conflict=conflict,
        )

    oi = ti = 0
    k = 0
    while oi < len(ours_hunks) or ti < len(theirs_hunks):
        ours_hunk = ours_hunks[oi] if oi < len(ours_hunks) else None
        theirs_hunk = theirs_hunks[ti] if ti < len(theirs_hunks) else None

        if theirs_hunk is None or (ours_hunk is not None and ours_hunk.start < theirs_hunk.start):
            assert ours_hunk is not None
            conflicts = any(_hunks_conflict(ours_hunk, other) for other in theirs_hunks)
            emit_base(k, ours_hunk.start)
            k = ours_hunk.start
            if conflicts:
                # Theirs wins the preview; walk their hunks across our range and
                # keep untouched base paragraphs between them.
                while ti < len(theirs_hunks) and theirs_hunks[ti].start < ours_hunk.end:
                    other = theirs_hunks[ti]
                    if other.start > k:
                        emit_base(k, other.start)
                        k = other.start
                    emit_rows(other.rows)
                    k = max(k, other.end)
                    ti += 1
                if k < ours_hunk.end:
                    emit_base(k, ours_hunk.end)
                items.extend(items_for(ours_hunk, conflict=True))
            else:
                emit_rows(ours_hunk.rows)
                items.extend(items_for(ours_hunk, conflict=False))
            k = max(k, ours_hunk.end)
            oi += 1
            continue

        if ours_hunk is not None and ours_hunk.start == theirs_hunk.start:
            assert theirs_hunk is not None
            if _hunks_conflict(ours_hunk, theirs_hunk):
                overlap_end = max(ours_hunk.end, theirs_hunk.end)
                emit_base(k, theirs_hunk.start)
                emit_rows(theirs_hunk.rows)
                if theirs_hunk.end < overlap_end:
                    # Theirs did not change the rest of our hunk's range; keep it.
                    emit_base(theirs_hunk.end, overlap_end)
                items.extend(items_for(ours_hunk, conflict=True))
                k = overlap_end
            else:
                emit_base(k, ours_hunk.start)
                ours_zero = ours_hunk.start == ours_hunk.end
                theirs_zero = theirs_hunk.start == theirs_hunk.end
                if ours_zero and theirs_zero:
                    # Identical insertions: emit the shared content once.
                    emit_rows(ours_hunk.rows)
                elif ours_zero:
                    # Our insertion sits at the edge of their replacement.
                    emit_rows(ours_hunk.rows)
                    emit_rows(theirs_hunk.rows)
                elif theirs_zero:
                    # Their insertion sits at the edge of our replacement.
                    emit_rows(theirs_hunk.rows)
                    emit_rows(ours_hunk.rows)
                else:
                    # Identical replacements: emit the shared content once.
                    emit_rows(ours_hunk.rows)
                items.extend(items_for(ours_hunk, conflict=False))
                k = max(ours_hunk.end, theirs_hunk.end)
            oi += 1
            ti += 1
            continue

        assert theirs_hunk is not None
        # Theirs acts first; our hunks starting strictly inside its range conflict.
        inside = [
            hunk for hunk in ours_hunks[oi:] if theirs_hunk.start < hunk.start < theirs_hunk.end
        ]
        emit_base(k, theirs_hunk.start)
        emit_rows(theirs_hunk.rows)
        overlap_end = theirs_hunk.end
        if inside:
            for hunk in inside:
                items.extend(items_for(hunk, conflict=True))
                overlap_end = max(overlap_end, hunk.end)
            while oi < len(ours_hunks) and ours_hunks[oi].start < theirs_hunk.end:
                oi += 1
            if theirs_hunk.end < overlap_end:
                emit_base(theirs_hunk.end, overlap_end)
        k = overlap_end
        ti += 1

    emit_base(k, total)
    return ParagraphMergeResult(merged_text=_normalize_rows(merged), items=items)


def hunks_from_ops(ops: list[ParagraphOp]) -> list[_Hunk]:
    """Build merge hunks directly from submitted paragraph ops.

    Ops carry the submitter's declared intent, so each op becomes its own hunk
    and stays independent of adjacent changes. Ops must have distinct indices
    (:func:`apply_paragraph_ops` validates that); an insert at index ``i`` sorts
    before a modify/delete at ``i``.
    """

    def rows_from_text(text: str | None) -> tuple[tuple[str, str, str], ...]:
        return tuple(("", paragraph, "\n\n") for paragraph in paragraph_texts(text or ""))

    hunks: list[_Hunk] = []
    for op in sorted(ops, key=lambda item: (item.index, 0 if item.insert else 1)):
        if op.insert:
            hunks.append(_Hunk(op.index, op.index, rows_from_text(op.text)))
        elif op.deleted:
            hunks.append(_Hunk(op.index, op.index + 1, ()))
        else:
            hunks.append(_Hunk(op.index, op.index + 1, rows_from_text(op.text)))
    return hunks


def _normalize_rows(rows: list[list[str]]) -> str:
    """Join rows, normalizing separators at merge junctions.

    Paragraph text and per-paragraph separators are preserved; two canonical
    adjustments keep results readable: internal rows losing their separator
    across a merge junction get a blank-line break, and trailing blank lines are
    collapsed to nothing.
    """
    for i, row in enumerate(rows):
        if i == len(rows) - 1:
            row[2] = ""
        elif row[2] == "":
            row[2] = "\n\n"
    return "".join(prefix + text + separator for prefix, text, separator in rows)


def _hunks_from_opcodes(
    opcodes: Sequence[tuple[str, int, int, int, int]],
    segments: list[ParagraphSegment],
) -> list[_Hunk]:
    """Convert SequenceMatcher opcodes into hunks with replacement rows."""
    hunks: list[_Hunk] = []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            continue
        rows = tuple(
            (segment.prefix, segment.text, segment.separator) for segment in segments[j1:j2]
        )
        hunks.append(_Hunk(start=i1, end=i2, rows=rows))
    return hunks


def _hunks_conflict(ours: _Hunk, theirs: _Hunk) -> bool:
    """Return whether the two hunks cannot be applied independently.

    Rules: two insertions at the same gap conflict unless they insert identical
    text; an insertion strictly inside a replacement range conflicts; overlapping
    replacement ranges conflict unless they are the same range with identical
    content. Insertions at the edges of a range merge cleanly, matching GNU
    diff3 behavior.
    """
    ours_zero = ours.start == ours.end
    theirs_zero = theirs.start == theirs.end
    if ours_zero and theirs_zero:
        return ours.start == theirs.start and ours.texts != theirs.texts
    if ours_zero:
        return theirs.start < ours.start < theirs.end
    if theirs_zero:
        return ours.start < theirs.start < ours.end
    overlapping = max(ours.start, theirs.start) < min(ours.end, theirs.end)
    if not overlapping:
        return False
    same_change = (
        ours.start == theirs.start and ours.end == theirs.end and ours.texts == theirs.texts
    )
    return not same_change


def _items_from_chunks(
    base_start: int,
    base_chunk: list[str],
    ours_chunk: list[str],
    *,
    conflict: bool,
) -> list[MergeItem]:
    """Diff one changed hunk into per-paragraph items in base coordinates."""
    matcher = difflib.SequenceMatcher(None, base_chunk, ours_chunk, autojunk=False)
    items: list[MergeItem] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            for k in range(max(i2 - i1, j2 - j1)):
                has_base = i1 + k < i2
                has_ours = j1 + k < j2
                base_text = base_chunk[i1 + k] if has_base else ""
                proposed = ours_chunk[j1 + k] if has_ours else None
                if has_base and has_ours:
                    if base_text == proposed:
                        continue
                    items.append(
                        MergeItem(
                            base_start + i1 + k,
                            MergeChangeType.MODIFIED,
                            conflict,
                            base_text,
                            proposed,
                        )
                    )
                elif has_base:
                    items.append(
                        MergeItem(
                            base_start + i1 + k,
                            MergeChangeType.DELETED,
                            conflict,
                            base_text,
                            None,
                        )
                    )
                else:
                    items.append(
                        MergeItem(
                            base_start + i2,
                            MergeChangeType.INSERTED,
                            conflict,
                            "",
                            proposed,
                        )
                    )
        elif tag == "delete":
            for k in range(i1, i2):
                items.append(
                    MergeItem(
                        base_start + k, MergeChangeType.DELETED, conflict, base_chunk[k], None
                    )
                )
        elif tag == "insert":
            for j in range(j1, j2):
                items.append(
                    MergeItem(
                        base_start + i2, MergeChangeType.INSERTED, conflict, "", ours_chunk[j]
                    )
                )
    return items
