from copy import deepcopy
import hashlib

import pytest

from ai_engine.tajweed_integrity import (
    extract_utf16_phrase,
    validate_annotation_integrity,
    find_overlapping_annotations,
)


def annotation():

    text = "Synthetic practice text"

    fingerprint = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    return {
        "annotation_id": "TEST-ANN-001",
        "verse_id": "78:1",
        "rule_id": "TEST-RULE",
        "source_id": "TEST-SOURCE",

        "arabic_text": text,

        "arabic_text_sha256": fingerprint,

        "verse_text_sha256": fingerprint,

        "text_edition": "Synthetic",

        "verse_text_edition": "Synthetic",

        "offset_unit": "utf16",

        "start_offset": 0,

        "end_offset": 9,

        "reviewed_phrase": "Synthetic",

        "verified": False,
    }


def test_valid_annotation():

    row = annotation()

    result = validate_annotation_integrity(
        row,
        "78:1",
    )

    assert result == {
        "valid": True,
        "issues": [],
    }


@pytest.mark.parametrize(
    "field,value,issue",
    [
        (
            "annotation_id",
            "",
            "missing_annotation_id",
        ),
        (
            "rule_id",
            None,
            "missing_rule_id",
        ),
        (
            "source_id",
            "",
            "missing_source_id",
        ),
        (
            "verse_id",
            "2:1",
            "invalid_verse_reference",
        ),
        (
            "arabic_text",
            "",
            "missing_arabic_text",
        ),
        (
            "arabic_text",
            "Changed text",
            "verse_hash_mismatch",
        ),
        (
            "arabic_text_sha256",
            None,
            "invalid_verse_hash",
        ),
        (
            "arabic_text_sha256",
            "x" * 64,
            "invalid_verse_hash",
        ),
        (
            "arabic_text_sha256",
            "a" * 64,
            "verse_hash_mismatch",
        ),
        (
            "verse_text_sha256",
            None,
            "invalid_annotation_hash",
        ),
        (
            "verse_text_sha256",
            "b" * 64,
            "annotation_hash_mismatch",
        ),
        (
            "text_edition",
            "Other edition",
            "text_edition_mismatch",
        ),
        (
            "verse_text_edition",
            None,
            "text_edition_mismatch",
        ),
        (
            "offset_unit",
            "codepoint",
            "unsupported_offset_unit",
        ),
        (
            "reviewed_phrase",
            "Wrong phrase",
            "reviewed_phrase_mismatch",
        ),
        (
            "reviewed_phrase",
            "",
            "missing_reviewed_phrase",
        ),
    ],
)
def test_integrity_failure(
    field,
    value,
    issue,
):

    row = annotation()

    row[field] = value

    result = validate_annotation_integrity(
        row
    )

    assert result["valid"] is False
    assert issue in result["issues"]


@pytest.mark.parametrize(
    "start,end",
    [
        (-1, 9),
        (0, 100),
        (9, 0),
        (0, 0),
        (False, 9),
        (0, True),
        (0.0, 9),
        (0, "9"),
    ],
)
def test_invalid_offsets(start, end):

    row = annotation()

    row["start_offset"] = start
    row["end_offset"] = end

    result = validate_annotation_integrity(
        row
    )

    assert result["valid"] is False

    assert (
        "invalid_utf16_range"
        in result["issues"]
    )


def test_expected_verse_mismatch():

    result = validate_annotation_integrity(
        annotation(),
        "78:2",
    )

    assert result["valid"] is False

    assert (
        "verse_reference_mismatch"
        in result["issues"]
    )


def test_utf16_supplementary_character():

    text = "A\U0001f600B"

    assert extract_utf16_phrase(
        text,
        1,
        3,
    ) == "\U0001f600"


@pytest.mark.parametrize(
    "start,end",
    [
        (1, 2),
        (2, 3),
    ],
)
def test_split_surrogate_pair_rejected(
    start,
    end,
):

    with pytest.raises(ValueError):

        extract_utf16_phrase(
            "A\U0001f600B",
            start,
            end,
        )


def test_combining_marks_preserved():

    text = "a\u0301b"

    assert extract_utf16_phrase(
        text,
        0,
        2,
    ) == "a\u0301"


def test_unicode_not_normalized():

    row = annotation()

    text = "a\u0301"

    digest = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    row.update({
        "arabic_text": text,
        "arabic_text_sha256": digest,
        "verse_text_sha256": digest,
        "start_offset": 0,
        "end_offset": 2,
        "reviewed_phrase": "\u00e1",
    })

    result = validate_annotation_integrity(
        row
    )

    assert result["valid"] is False

    assert (
        "reviewed_phrase_mismatch"
        in result["issues"]
    )


def test_invalid_annotation_type():

    assert validate_annotation_integrity(
        None
    )["valid"] is False


def test_integrity_does_not_authorize_record():

    row = annotation()

    original = deepcopy(row)

    assert validate_annotation_integrity(
        row
    )["valid"]

    assert row == original
    assert row["verified"] is False


def second_annotation(**overrides):

    row = annotation()

    row.update({
        "annotation_id": "TEST-ANN-002",
        "start_offset": 3,
        "end_offset": 12,
    })

    row.update(overrides)

    return row


def test_overlap_detected():

    records = [
        annotation(),
        second_annotation(),
    ]

    assert len(
        find_overlapping_annotations(
            records
        )
    ) == 1


def test_adjacent_annotations_not_overlapping():

    records = [
        annotation(),
        second_annotation(
            start_offset=9,
            end_offset=12,
        ),
    ]

    assert find_overlapping_annotations(
        records
    ) == []


def test_different_verses_not_overlapping():

    records = [
        annotation(),
        second_annotation(
            verse_id="78:2"
        ),
    ]

    assert find_overlapping_annotations(
        records
    ) == []


def test_overlaps_do_not_modify_annotations():

    records = [
        annotation(),
        second_annotation(),
    ]

    original = deepcopy(records)

    find_overlapping_annotations(records)

    assert records == original


def test_missing_note_does_not_affect_integrity():

    row = annotation()

    row["note_en"] = None
    row["note_ms"] = None

    assert validate_annotation_integrity(
        row
    )["valid"] is True
