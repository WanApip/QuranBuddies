import hashlib

from unittest.mock import Mock

import pytest

from ai_engine.production_rag import ProductionRAG
from ai_engine.evidence_formatter import format_evidence
from ai_engine.mysql_verse_service import MySQLVerseService
from ai_engine.exact_verse_response import build_exact_response


def evidence(category="tajweed"):

    return {
        "record_id": "TEST-001",
        "category": category,
        "language": "en",
        "snippet": "Synthetic reviewed test evidence.",
        "verse_ids": ["78:1"],
        "source_id": "TEST-SOURCE",
        "verified": True,
        "source_verified": True,
        "approved_for_rag": True,
        "content_review_status": "approved",
        "emotion_id": "worry",
        "mapping_id": "EMO-WOR-001",
    }


def pipeline(row):

    retriever = Mock()
    retriever.retriever = None
    retriever.search.return_value = [row]

    llm = Mock()
    llm.generate.return_value = {
        "complete": True,
        "json_valid": True,
        "parsed_json": {
            "status": "answered",
            "answer": "Synthetic reviewed response.",
            "citations": ["TEST-SOURCE"],
        },
    }

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=Mock(),
        llm=llm,
    )

    return rag, llm


CASES = [
    ("tajweed", "Explain Tajweed"),
    ("story", "Tell me a Quranic story"),
    ("emotion", "I am worried"),
]


@pytest.mark.parametrize("category,question", CASES)
def test_explicit_rag_approval_accepted(category, question):

    rag, llm = pipeline(evidence(category))

    result = rag.chat(question)

    assert result["confidence_status"] == "answered"

    llm.generate.assert_called_once()


@pytest.mark.parametrize("category,question", CASES)
@pytest.mark.parametrize("approval", [False, None, "missing"])
def test_missing_or_invalid_approval_rejected(
    category, question, approval
):

    row = evidence(category)

    if approval == "missing":
        del row["approved_for_rag"]
    else:
        row["approved_for_rag"] = approval

    rag, llm = pipeline(row)

    result = rag.chat(question)

    assert result["confidence_status"] == "insufficient_evidence"
    assert result["api_attempted"] is False
    assert result["citations"] == []

    llm.generate.assert_not_called()


@pytest.mark.parametrize("category,question", CASES)
def test_empty_verse_references_rejected(category, question):

    row = evidence(category)
    row["verse_ids"] = []

    rag, llm = pipeline(row)

    result = rag.chat(question)

    assert result["confidence_status"] == "insufficient_evidence"
    assert result["api_attempted"] is False

    llm.generate.assert_not_called()


@pytest.mark.parametrize("mapping_id", [None, "", "   "])
def test_invalid_emotion_mapping_rejected(mapping_id):

    row = evidence("emotion")
    row["mapping_id"] = mapping_id

    rag, llm = pipeline(row)

    result = rag.chat("I am worried")

    assert result["confidence_status"] == "insufficient_evidence"

    llm.generate.assert_not_called()


def mysql_verse_row():

    return {
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "arabic_text": "Synthetic Arabic test content.",
        "arabic_text_sha256": hashlib.sha256(
            "Synthetic Arabic test content.".encode("utf-8")
        ).hexdigest(),
        "scope": "Juz 30",
        "text_edition": "test-edition",
        "text_version": "1",
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
        "source_id": "TEST-AR",
        "source_title": "Synthetic Arabic source",
        "source_url": "https://example.invalid",
        "source_attribution": "Test attribution",
    }


def mysql_translation_row():

    return {
        "language_code": "en",
        "translation_text": "Synthetic English translation.",
        "translator": "Test translator",
        "source_id": "TEST-EN",
        "source_title": "Synthetic translation source",
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
    }


def service_with_mock_rows(row):

    service = MySQLVerseService(
        connection_factory=Mock()
    )

    service._fetchone = Mock(return_value=row)

    service._fetchall = Mock(
        return_value=[mysql_translation_row()]
    )

    return service


def test_mysql_response_compatible_with_exact_translation():

    service = service_with_mock_rows(
        mysql_verse_row()
    )

    verse = service.get_verse("78:1")

    assert verse["source_verified"] is True

    result = build_exact_response(
        verse,
        "78:1",
        "translation",
        "en",
    )

    assert result["answer"]["status"] == "answered"

    assert result["answer"]["citations"] == [
        "TEST-AR",
        "TEST-EN",
    ]

    assert result["verses"][0]["translation_en"] == (
        "Synthetic English translation."
    )


def test_mysql_rejects_unverified_arabic_source():

    row = mysql_verse_row()
    row["source_verified"] = 0

    service = service_with_mock_rows(row)

    assert service.get_verse("78:1") is None

    service._fetchall.assert_not_called()


@pytest.mark.parametrize("source_verified", [False, None])
def test_exact_response_rejects_invalid_source_approval(
    source_verified
):

    service = service_with_mock_rows(
        mysql_verse_row()
    )

    verse = service.get_verse("78:1")
    verse["source_verified"] = source_verified

    result = build_exact_response(
        verse,
        "78:1",
        "verse_read",
        "en",
    )

    assert result["answer"]["status"] == "insufficient_evidence"
    assert result["answer"]["citations"] == []
    assert result["verses"] == []
