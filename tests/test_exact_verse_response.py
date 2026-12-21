from copy import deepcopy
from unittest.mock import Mock

import pytest

from ai_engine.exact_verse_response import build_exact_response
from ai_engine.production_rag import ProductionRAG
from ai_engine.query_router import QueryRouter
from ai_engine.conversation_context import Context, resolve


def approved_verse(verse_id="78:1"):

    return {
        "verse_id": verse_id,
        "arabic_text": "SYNTHETIC ARABIC TEST TEXT",
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
        "source": {
            "source_id": "TEST-AR",
            "title": "Synthetic Arabic source",
        },
        "translations": {
            "en": {
                "language_code": "en",
                "translation_text": "Synthetic English translation.",
                "translator": "Test translator",
                "source_id": "TEST-EN",
                "source_title": "Synthetic English source",
                "verified": 1,
                "source_verified": 1,
                "content_review_status": "approved",
            },
            "ms": {
                "language_code": "ms",
                "translation_text": "Teks terjemahan ujian.",
                "translator": "Penterjemah ujian",
                "source_id": "TEST-MS",
                "source_title": "Synthetic Malay source",
                "verified": 1,
                "source_verified": 1,
                "content_review_status": "approved",
            },
        },
    }


@pytest.mark.parametrize(
    "language, expected_source, expected_text",
    [
        ("en", "TEST-EN", "Synthetic English translation."),
        ("ms", "TEST-MS", "Teks terjemahan ujian."),
    ],
)
def test_approved_translation(language, expected_source, expected_text):

    result = build_exact_response(
        approved_verse(),
        "78:1",
        "translation",
        language,
    )

    assert result["answer"]["status"] == "answered"
    assert expected_text in result["answer"]["answer"]

    assert result["answer"]["citations"] == [
        "TEST-AR", expected_source
    ]

    assert len(result["verses"]) == 1


def test_approved_arabic_reading():

    result = build_exact_response(
        approved_verse(),
        "78:1",
        "verse_read",
        "en",
    )

    assert result["answer"]["status"] == "answered"
    assert result["answer"]["citations"] == ["TEST-AR"]
    assert "SYNTHETIC ARABIC TEST TEXT" in result["answer"]["answer"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("content_review_status", "pending"),
        ("arabic_text", ""),
        ("verse_id", "78:2"),
        ("source", {}),
    ],
)
def test_invalid_or_unapproved_verse(field, value):

    verse = approved_verse()
    verse[field] = value

    result = build_exact_response(
        verse, "78:1", "translation", "en"
    )

    assert result["answer"]["status"] == "insufficient_evidence"
    assert result["answer"]["citations"] == []
    assert result["verses"] == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("source_verified", 0),
        ("content_review_status", "pending"),
        ("translation_text", ""),
        ("source_id", ""),
        ("language_code", "ms"),
    ],
)
def test_invalid_or_unapproved_translation(field, value):

    verse = approved_verse()
    verse["translations"]["en"][field] = value

    result = build_exact_response(
        verse, "78:1", "translation", "en"
    )

    assert result["answer"]["status"] == "insufficient_evidence"
    assert result["verses"] == []


def test_missing_requested_translation():

    verse = approved_verse()
    del verse["translations"]["en"]

    result = build_exact_response(
        verse, "78:1", "translation", "en"
    )

    assert result["answer"]["status"] == "insufficient_evidence"


def test_no_verse_available():

    result = build_exact_response(
        None, "78:1", "translation", "en"
    )

    assert result["answer"]["status"] == "insufficient_evidence"


@pytest.mark.parametrize(
    "message, target",
    [
        ("Translate 78:1 into Malay", "ms"),
        ("Terjemahkan ayat 78:1 dalam bahasa Inggeris", "en"),
    ],
)
def test_explicit_target_language(message, target):

    result = QueryRouter(production=True).route(message)

    assert result["route"] == "exact_verse"
    assert result["translation_language"] == target


@pytest.mark.parametrize(
    "message, expected_intent",
    [
        ("Translate 78:1", "translation"),
        ("Terjemahkan 78:1", "translation"),
        ("Read verse 78:1", "verse_read"),
    ],
)
def test_production_exact_response_skips_llm(
    message, expected_intent
):

    retriever = Mock()
    retriever.retriever = None

    verse_service = Mock()
    verse_service.get_verse.return_value = approved_verse()

    llm = Mock()

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    result = rag.chat(message)

    assert result["intent"] == expected_intent
    assert result["confidence_status"] == "answered"
    assert result["route"] == "exact_verse"
    assert result["api_attempted"] is False

    assert result["citation_details"]
    assert result["verses"]

    verse_service.get_verse.assert_called_once_with("78:1")
    retriever.search.assert_not_called()
    verse_service.lookup.assert_not_called()
    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "intent, expected_query",
    [
        ("translation", "Translate 78:2"),
        ("verse_read", "Read verse 78:2"),
        ("tajweed_verse", "Show Tajweed rules for 78:2"),
    ],
)
def test_next_verse_preserves_intent(intent, expected_query):

    context = Context(
        topic="Previous test question",
        language="en",
        intent=intent,
        verse_id="78:1",
        translation_language="ms",
    )

    result = resolve("Next verse", context)

    assert result["query"] == expected_query

    if intent == "translation":
        assert result["translation_language"] == "ms"


def test_translation_preserves_original_text():

    verse = approved_verse()
    original = deepcopy(verse)

    result = build_exact_response(
        verse, "78:1", "translation", "en",
        translation_language="ms",
    )

    assert verse == original

    returned = result["verses"][0]

    assert returned["translation_ms"] == (
        original["translations"]["ms"]["translation_text"]
    )

    assert returned["translation_en"] is None
