import hashlib
import json

from copy import deepcopy
from unittest.mock import Mock

import pytest

from ai_engine.tajweed_authorization import (
    authorized_annotation,
    build_display_annotation,
    build_annotation_evidence,
    provenance_matches,
)

from ai_engine.mysql_tajweed_service import (
    MySQLTajweedService,
)


def fixture():

    text = "Synthetic practice text"

    digest = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    return {
        "annotation_id": "TEST-ANN-001",

        "verse_id": "78:1",

        "rule_id": "TEST-RULE-001",

        "arabic_text": text,

        "arabic_text_sha256": digest,

        "verse_text_sha256": digest,

        "text_edition": "Synthetic",

        "verse_text_edition": "Synthetic",

        "text_version": "1.0",

        "arabic_source_id": "TEST-AR",

        "scope": "Juz 30",

        "offset_unit": "utf16",

        "start_offset": 0,

        "end_offset": 9,

        "reviewed_phrase": "Synthetic",

        "rule_name_en": "Synthetic rule",

        "rule_name_ms": "Hukum sintetik",

        "description_en": (
            "Synthetic general description."
        ),

        "description_ms": (
            "Penerangan umum sintetik."
        ),

        "note_en": None,

        "note_ms": None,

        "source_id": "TEST-SOURCE",

        "rule_source_id": "TEST-SOURCE",

        "source_title": "Synthetic test source",

        "source_url": None,

        "source_attribution": "Test fixture",

        "verified": 1,

        "verse_verified": 1,

        "verse_source_verified": 1,

        "rule_verified": 1,

        "source_verified": 1,

        "rule_source_verified": 1,

        "content_review_status": "approved",

        "verse_review_status": "approved",

        "provenance_count": 1,

        "approved_for_public_display": 1,

        "approved_for_rag": 1,

        "original_record_json": {
            "annotation_id": "TEST-ANN-001",

            "verse_id": "78:1",

            "educational_rule_id": "TEST-RULE-001",

            "display_utf16_start": 0,

            "display_utf16_end": 9,

            "display_matched_text": "Synthetic",

            "arabic_text_sha256": digest,

            "arabic_text_edition": "Synthetic",

            "arabic_text_version": "1.0",

            "arabic_source_id": "TEST-AR",

            "start_inclusive": True,

            "end_exclusive": True,

            "verified": False,

            "approved_for_highlighting": False,
        },
    }


def test_approved_display():

    row = fixture()

    result = build_display_annotation(
        row, "78:1"
    )

    assert result is not None

    assert result["annotation_id"] == (
        row["annotation_id"]
    )

    assert result["start_offset"] == 0
    assert result["end_offset"] == 9

    assert result["offset_unit"] == "utf16"

    assert result["end_exclusive"] is True

    assert result["verified"] is True

    assert result[
        "approved_for_public_display"
    ] is True

    assert "original_record_json" not in result


@pytest.mark.parametrize(
    "language",
    ["en", "ms"],
)
def test_general_description_fallback(language):

    row = fixture()

    result = build_annotation_evidence(
        row,
        "78:1",
        language,
    )

    assert result is not None

    assert result["explanation_type"] == (
        "general_rule_description"
    )

    assert row[
        "description_" + language
    ] in result["snippet"]

    assert result["approved_for_rag"] is True


@pytest.mark.parametrize(
    "language",
    ["en", "ms"],
)
def test_annotation_note_has_priority(language):

    row = fixture()

    row["note_" + language] = (
        "Synthetic annotation-specific note."
    )

    result = build_annotation_evidence(
        row,
        "78:1",
        language,
    )

    assert result["explanation_type"] == (
        "annotation_note"
    )

    assert row[
        "note_" + language
    ] in result["snippet"]

    assert row[
        "description_" + language
    ] not in result["snippet"]


def test_no_explanation_still_allows_display():

    row = fixture()

    row["description_en"] = None
    row["note_en"] = None

    assert build_display_annotation(
        row, "78:1"
    ) is not None

    assert build_annotation_evidence(
        row, "78:1", "en"
    ) is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("verse_verified", 0),
        ("verse_source_verified", 0),
        ("rule_verified", 0),
        ("source_verified", 0),
        ("rule_source_verified", 0),
        ("content_review_status", "pending"),
        ("verse_review_status", "pending"),
        ("scope", "Other"),
        ("verified", "1"),
        ("provenance_count", 0),
        ("provenance_count", 2),
        ("original_record_json", None),
        ("original_record_json", "invalid"),
        ("arabic_text_sha256", None),
        ("verse_text_sha256", None),
        ("reviewed_phrase", "Changed"),
    ],
)
def test_shared_authorization_failure(
    field,
    value,
):

    row = fixture()

    row[field] = value

    assert build_display_annotation(
        row, "78:1"
    ) is None

    assert build_annotation_evidence(
        row, "78:1", "en"
    ) is None


def test_display_only_approval():

    row = fixture()

    row["approved_for_rag"] = 0

    assert build_display_annotation(
        row, "78:1"
    ) is not None

    assert build_annotation_evidence(
        row, "78:1", "en"
    ) is None


def test_rag_only_approval():

    row = fixture()

    row["approved_for_public_display"] = 0

    assert build_display_annotation(
        row, "78:1"
    ) is None

    assert build_annotation_evidence(
        row, "78:1", "en"
    ) is not None


@pytest.mark.parametrize(
    "key,value",
    [
        ("annotation_id", "OTHER"),
        ("verse_id", "78:2"),
        ("educational_rule_id", "OTHER"),
        ("display_utf16_start", 1),
        ("display_utf16_end", 10),
        ("display_matched_text", "Changed"),
        ("arabic_text_sha256", "a" * 64),
        ("arabic_text_edition", "Other"),
        ("arabic_text_version", "2.0"),
        ("arabic_source_id", "OTHER"),
        ("end_exclusive", False),
        ("start_inclusive", False),
    ],
)
def test_provenance_mismatch(key, value):

    row = fixture()

    row["original_record_json"][key] = value

    assert provenance_matches(row) is False

    assert build_display_annotation(
        row, "78:1"
    ) is None

    assert build_annotation_evidence(
        row, "78:1", "en"
    ) is None


def test_json_provenance_string():

    row = fixture()

    row["original_record_json"] = json.dumps(
        row["original_record_json"]
    )

    assert provenance_matches(row)


def test_original_record_not_modified():

    row = fixture()

    original = deepcopy(row)

    build_display_annotation(row, "78:1")

    build_annotation_evidence(
        row, "78:1", "en"
    )

    assert row == original


def test_cross_source_description_rejected():

    row = fixture()

    row["rule_source_id"] = "OTHER"

    assert build_annotation_evidence(
        row, "78:1", "en"
    ) is None


def test_wrong_expected_verse():

    row = fixture()

    assert build_display_annotation(
        row, "78:2"
    ) is None


def test_unsupported_language():

    with pytest.raises(ValueError):

        build_annotation_evidence(
            fixture(), "78:1", "fr"
        )


def test_invalid_authorization_purpose():

    with pytest.raises(ValueError):

        authorized_annotation(
            fixture(),
            "78:1",
            purpose="unknown",
        )


def make_service(rows):

    cursor = Mock()

    cursor.fetchall.return_value = rows

    connection = Mock()

    connection.cursor.return_value = cursor

    factory = Mock(
        return_value=connection
    )

    service = MySQLTajweedService(
        connection_factory=factory
    )

    return service, factory, connection, cursor


def test_mysql_display_service():

    service, _, connection, cursor = (
        make_service([fixture()])
    )

    results = service.get_annotations(
        "78:1"
    )

    assert len(results) == 1

    cursor.execute.assert_called_once()

    assert cursor.execute.call_args.args[1] == (
        "78:1",
    )

    cursor.close.assert_called_once()
    connection.close.assert_called_once()


def test_mysql_rag_service():

    service, _, _, _ = make_service(
        [fixture()]
    )

    results = service.lookup(
        "78:1", "en"
    )

    assert len(results) == 1

    assert results[0]["category"] == "tajweed"


def test_mysql_pending_record_excluded():

    row = fixture()

    row["verified"] = 0

    service, _, _, _ = make_service([row])

    assert service.get_annotations(
        "78:1"
    ) == []

    assert service.lookup(
        "78:1", "en"
    ) == []


def test_mysql_invalid_verse_skips_connection():

    service, factory, _, _ = (
        make_service([])
    )

    assert service.get_annotations(
        "2:1"
    ) == []

    factory.assert_not_called()


def test_mysql_empty_records():

    service, _, _, _ = make_service([])

    assert service.get_annotations(
        "78:1"
    ) == []

    assert service.lookup(
        "78:1", "en"
    ) == []


def test_mysql_connection_closed_after_error():

    service, _, connection, cursor = (
        make_service([])
    )

    cursor.execute.side_effect = (
        RuntimeError("Synthetic SQL failure")
    )

    with pytest.raises(RuntimeError):

        service.get_annotations("78:1")

    cursor.close.assert_called_once()
    connection.close.assert_called_once()
