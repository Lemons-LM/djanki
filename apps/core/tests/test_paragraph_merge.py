"""Tests for paragraph segmentation and the three-way merge."""

import pytest

from apps.core.exceptions import ContentValidationError
from apps.core.services.paragraphs import (
    ParagraphOp,
    apply_paragraph_ops,
    hunks_from_ops,
    join_segments,
    paragraph_texts,
    split_paragraph_segments,
    three_way_merge,
)

LOSSLESS_TEXTS = [
    "A",
    "A\n\nB\n\nC",
    "A\n\n\n\nB",
    "C\n",
    "C\n\n\n",
    "\n\nleading",
    "intro\n== H ==\nrest",
    "== H1 ==\nintro\n\n== H2 ==\nbody line1\nbody line2\n\nC\n\n",
    "para one\nsoft wrapped\n\npara two",
    "",
    "\n\n",
]


def items(result):
    """Reduce a merge result's items to comparable tuples."""
    return [
        (
            item.paragraph_index,
            str(item.change_type),
            item.conflict,
            item.base_text,
            item.proposed_text,
        )
        for item in result.items
    ]


@pytest.mark.parametrize("text", LOSSLESS_TEXTS)
def test_split_join_is_lossless(text):
    """Splitting and rejoining rebuilds canonical text byte for byte."""
    assert join_segments(split_paragraph_segments(text)) == text


def test_split_heading_starts_new_block():
    """A heading line begins a new paragraph even without a blank line."""
    assert paragraph_texts("intro\n== H ==\nrest") == ["intro", "== H ==\nrest"]


def test_merge_only_ours_changed():
    """A paragraph changed only by the submitter merges automatically."""
    result = three_way_merge("A\n\nB\n\nC", "A\n\nB2\n\nC", "A\n\nB\n\nC")
    assert result.merged_text == "A\n\nB2\n\nC"
    assert items(result) == [(1, "modified", False, "B", "B2")]


def test_merge_only_theirs_changed():
    """A paragraph changed only by a concurrent editor carries no items."""
    result = three_way_merge("A\n\nB\n\nC", "A\n\nB\n\nC", "A\n\nB2\n\nC")
    assert result.merged_text == "A\n\nB2\n\nC"
    assert items(result) == []


def test_merge_conflict_both_modified_same_paragraph():
    """Both sides rewriting the same paragraph conflicts; the preview keeps theirs."""
    result = three_way_merge("A\n\nB\n\nC", "A\n\nB2\n\nC", "A\n\nB3\n\nC")
    assert result.merged_text == "A\n\nB3\n\nC"
    assert items(result) == [(1, "modified", True, "B", "B2")]


def test_merge_conflict_delete_versus_modify():
    """Their deletion versus our modification conflicts."""
    result = three_way_merge("A\n\nB\n\nC", "A\n\nB2\n\nC", "A\n\nC")
    assert result.merged_text == "A\n\nC"
    assert items(result) == [(1, "modified", True, "B", "B2")]


def test_merge_conflict_modify_versus_delete():
    """Our deletion versus their modification conflicts."""
    result = three_way_merge("A\n\nB\n\nC", "A\n\nC", "A\n\nB2\n\nC")
    assert result.merged_text == "A\n\nB2\n\nC"
    assert items(result) == [(1, "deleted", True, "B", None)]


def test_merge_conflict_same_gap_insert():
    """Two different insertions at the same gap conflict."""
    result = three_way_merge("A", "A\n\nX", "A\n\nY")
    assert result.merged_text == "A\n\nY"
    assert items(result) == [(1, "inserted", True, "", "X")]


def test_merge_agreement_same_gap_insert():
    """Identical insertions at the same gap agree instead of conflicting."""
    result = three_way_merge("A", "A\n\nX", "A\n\nX")
    assert result.merged_text == "A\n\nX"
    assert items(result) == [(1, "inserted", False, "", "X")]


def test_merge_clean_insert_next_to_their_modify():
    """An insertion adjacent to their modified paragraph merges cleanly."""
    result = three_way_merge(
        "A\n\nB\n\nC",
        "A\n\nX\n\nB\n\nC",
        "A\n\nB2\n\nC",
        ours_hunks=hunks_from_ops([ParagraphOp(index=1, text="X", insert=True)]),
    )
    assert result.merged_text == "A\n\nX\n\nB2\n\nC"
    assert items(result) == [(1, "inserted", False, "", "X")]


def test_merge_clean_insert_next_to_their_delete():
    """An insertion adjacent to their deleted paragraph merges cleanly."""
    result = three_way_merge(
        "A\n\nB\n\nC",
        "A\n\nX\n\nB\n\nC",
        "A\n\nC",
        ours_hunks=hunks_from_ops([ParagraphOp(index=1, text="X", insert=True)]),
    )
    assert result.merged_text == "A\n\nX\n\nC"
    assert items(result) == [(1, "inserted", False, "", "X")]


def test_merge_declared_ops_keep_adjacent_changes_independent():
    """Modify one paragraph and insert after it: only the modify conflicts."""
    result = three_way_merge(
        "A\n\nB\n\nC",
        "A\n\nB2\n\nX\n\nC",
        "A\n\nB3\n\nC",
        ours_hunks=hunks_from_ops(
            [ParagraphOp(index=1, text="B2"), ParagraphOp(index=2, text="X", insert=True)]
        ),
    )
    assert result.merged_text == "A\n\nB3\n\nX\n\nC"
    assert items(result) == [
        (1, "modified", True, "B", "B2"),
        (2, "inserted", False, "", "X"),
    ]


def test_merge_independent_paragraph_changes():
    """Changes to different paragraphs from both sides merge together."""
    result = three_way_merge("A\n\nB\n\nC", "A2\n\nB\n\nC", "A\n\nB\n\nC2")
    assert result.merged_text == "A2\n\nB\n\nC2"
    assert items(result) == [(0, "modified", False, "A", "A2")]


def test_merge_multi_paragraph_insert_text():
    """One insert op carrying blank-line-separated text inserts several paragraphs."""
    result = three_way_merge(
        "A\n\nB",
        "A\n\nX\n\nY\n\nB",
        "A\n\nB2",
        ours_hunks=hunks_from_ops([ParagraphOp(index=1, text="X\n\nY", insert=True)]),
    )
    assert result.merged_text == "A\n\nX\n\nY\n\nB2"
    assert [item.proposed_text for item in result.items] == ["X", "Y"]


def test_merge_insert_into_empty_base():
    """Inserting into an empty page works."""
    result = three_way_merge("", "X", "")
    assert result.merged_text == "X"
    assert items(result) == [(0, "inserted", False, "", "X")]


def test_merge_no_changes():
    """Identical texts produce no items and the base text."""
    result = three_way_merge("A\n\nB", "A\n\nB", "A\n\nB")
    assert result.merged_text == "A\n\nB"
    assert items(result) == []


def test_apply_paragraph_ops_modify_delete_insert():
    """Ops rebuild the text: modify, delete and insert at base indices."""
    text = apply_paragraph_ops(
        "A\n\nB\n\nC",
        [
            ParagraphOp(index=1, text="B2"),
            ParagraphOp(index=0, text="Top", insert=True),
        ],
    )
    assert text == "Top\n\nA\n\nB2\n\nC"


def test_apply_paragraph_ops_rejects_duplicate_index():
    """Two ops on the same paragraph index are rejected."""
    with pytest.raises(ContentValidationError):
        apply_paragraph_ops(
            "A\n\nB",
            [ParagraphOp(index=0, text="X"), ParagraphOp(index=0, text="Y")],
        )


def test_apply_paragraph_ops_rejects_out_of_range():
    """Indices beyond the base paragraphs are rejected."""
    with pytest.raises(ContentValidationError):
        apply_paragraph_ops("A", [ParagraphOp(index=5, text="X")])
    with pytest.raises(ContentValidationError):
        apply_paragraph_ops("A", [ParagraphOp(index=2, text="X", insert=True)])


def test_apply_paragraph_ops_requires_text():
    """Modifies and inserts need text; deletes must not carry any."""
    with pytest.raises(ContentValidationError):
        apply_paragraph_ops("A", [ParagraphOp(index=0)])
    with pytest.raises(ContentValidationError):
        apply_paragraph_ops("A", [ParagraphOp(index=0, insert=True)])
    with pytest.raises(ContentValidationError):
        apply_paragraph_ops("A", [ParagraphOp(index=0, text="X", deleted=True)])
