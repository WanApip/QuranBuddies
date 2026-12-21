from unittest.mock import Mock

import pytest

from ai_engine.mysql_verse_service import MySQLVerseService
from ai_engine.production_rag import ProductionRAG

from ai_engine.tajweed_authorization import (
    build_annotation_evidence,
    build_display_annotation,
)

from test_production_evidence_authorization import (
    mysql_verse_row,
    mysql_translation_row,
    service_with_mock_rows,
)

from test_tajweed_authorization import fixture


def test_valid_exact_verse():

    service = service_with_mock_rows(mysql_verse_row())

    result = service.get_verse("78:1")

    assert result is not None
    assert result["verified"] is True
    assert result["translation_en"] == (
        "Synthetic English translation."
    )


def test_batch_verse_load_uses_two_queries_and_authorizes_each_record():

    first = mysql_verse_row()
    second = dict(first, verse_id="78:2", ayah_no=2)
    first_translation = dict(
        mysql_translation_row(),
        verse_id="78:1",
    )
    second_translation = dict(
        mysql_translation_row(),
        verse_id="78:2",
    )
    service = MySQLVerseService(connection_factory=Mock())
    service._fetchall = Mock(
        side_effect=[
            [first, second],
            [first_translation, second_translation],
        ]
    )

    result = service.get_verses(["78:1", "78:2"])

    assert set(result) == {"78:1", "78:2"}
    assert result["78:1"]["translation_en"] == (
        "Synthetic English translation."
    )
    assert result["78:2"]["translation_en"] == (
        "Synthetic English translation."
    )
    assert service._fetchall.call_count == 2


def test_batch_verse_load_skips_translations_for_unapproved_records():

    pending = mysql_verse_row()
    pending["verified"] = 0
    service = MySQLVerseService(connection_factory=Mock())
    service._fetchall = Mock(return_value=[pending])

    assert service.get_verses(["78:1"]) == {}
    service._fetchall.assert_called_once()


@pytest.mark.parametrize(
    "field,value",
    [
        ("arabic_text", "Modified text"),
        ("arabic_text_sha256", None),
        ("arabic_text_sha256", "b" * 64),
        ("scope", "Other"),
        ("verse_id", "78:2"),
        ("surah_no", 79),
        ("ayah_no", 2),
        ("text_version", None),
        ("text_edition", ""),
        ("source_id", ""),
        ("verified", 0),
        ("verified", "1"),
        ("source_verified", 0),
        ("source_verified", "1"),
        ("content_review_status", "pending"),
    ],
)
def test_invalid_exact_verse_rejected(field, value):

    row = mysql_verse_row()
    row[field] = value

    service = service_with_mock_rows(row)

    assert service.get_verse("78:1") is None

    service._fetchall.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("verified", "1"),
        ("source_verified", 0),
        ("source_verified", "1"),
        ("content_review_status", "pending"),
        ("translation_text", ""),
        ("translation_text", None),
        ("source_id", ""),
        ("language_code", "fr"),
    ],
)
def test_invalid_translation_excluded(field, value):

    service = service_with_mock_rows(mysql_verse_row())

    translation = mysql_translation_row()
    translation[field] = value

    service._fetchall.return_value = [translation]

    result = service.get_verse("78:1")

    assert result is not None
    assert result["translations"] == {}
    assert result["translation_en"] is None
    assert result["translation_ms"] is None


def make_pipeline():

    row = fixture()

    retriever = Mock()
    retriever.retriever = None

    verse_service = Mock()

    verse_service.lookup.return_value = [
        build_annotation_evidence(row, "78:1", "en")
    ]

    verse_service.get_verse.return_value = {
        "verse_id": "78:1",
        "arabic_text": row["arabic_text"],
        "arabic_text_sha256": row["arabic_text_sha256"],
        "text_edition": row["text_edition"],
        "text_version": row["text_version"],
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
    }

    display = build_display_annotation(row, "78:1")

    verse_service.get_annotations.return_value = [
        display
    ]

    llm = Mock()

    llm.generate.return_value = {
        "complete": True,
        "json_valid": True,
        "finish_reason": "stop",
        "truncated": False,
        "parsed_json": {
            "status": "answered",
            "answer": "Synthetic reviewed explanation.",
            "citations": [row["source_id"]],
        },
    }

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    return rag, verse_service, llm, display


def test_authorized_highlighting_returned():

    rag, _, _, display = make_pipeline()

    result = rag.chat("Explain Tajweed for 78:1")

    assert result["confidence_status"] == "answered"
    assert result["tajweed_annotations"] == [display]


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("approved_for_public_display", False),
        ("approved_for_public_display", 1),
        ("annotation_id", "OTHER-ANNOTATION"),
        ("source_id", "OTHER-SOURCE"),
        ("verse_id", "78:2"),
        ("offset_unit", "codepoint"),
        ("text_edition", "Other edition"),
        ("text_version", "2.0"),
        ("verse_text_sha256", "a" * 64),
        ("start_offset", -1),
        ("end_offset", 999),
        ("start_offset", False),
        ("reviewed_phrase", "Modified phrase"),
    ],
)
def test_unsafe_highlighting_excluded(field, value):

    rag, _, _, display = make_pipeline()

    display[field] = value

    result = rag.chat("Explain Tajweed for 78:1")

    assert result["confidence_status"] == "answered"

    assert result["tajweed_annotations"] == []


@pytest.mark.parametrize(
    "approval",
    [False, None, "missing"],
)
def test_exact_tajweed_requires_rag_approval(approval):

    rag, service, llm, _ = make_pipeline()

    evidence = service.lookup.return_value[0]

    if approval == "missing":
        del evidence["approved_for_rag"]
    else:
        evidence["approved_for_rag"] = approval

    result = rag.chat("Explain Tajweed for 78:1")

    assert result["confidence_status"] == "insufficient_evidence"
    assert result["api_attempted"] is False
    assert result["tajweed_annotations"] == []

    llm.generate.assert_not_called()
    service.get_annotations.assert_not_called()


def test_missing_verse_prevents_highlighting():

    rag, service, _, _ = make_pipeline()

    service.get_verse.return_value = None

    result = rag.chat("Explain Tajweed for 78:1")

    assert result["tajweed_annotations"] == []
    assert result["verses"] == []

    service.get_annotations.assert_not_called()
