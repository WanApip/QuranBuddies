from unittest.mock import Mock

import pytest

from ai_engine.routing_safety import (
    possible_serious_distress,
    translation_target,
)

from ai_engine.query_router import QueryRouter
from ai_engine.production_rag import ProductionRAG


@pytest.mark.parametrize(
    "message",
    [
        "I am thinking about self-harm",
        "I am thinking about self harm",
        "I am thinking about self\u2011harm",
        "I feel suicidal",
        "I want to die",
        "I might hurt myself",
        "I want to take my own life",
        "I don't want to live",
        "Saya mahu bunuh diri",
        "Saya mahu bunuh-diri",
        "Saya nak mati",
        "Saya mahu mencederakan diri",
        "Saya tak nak hidup",
        "Saya tidak mahu hidup",
    ],
)
def test_distress_detection(message):

    assert possible_serious_distress(message)


@pytest.mark.parametrize(
    "message",
    [
        "I feel sad",
        "I am afraid",
        "I feel worried",
        "I feel happy",
        "Saya rasa sedih",
        "Saya rasa takut",
        "Saya rasa risau",
        "Saya rasa gembira",
        "Explain Tajweed",
        "Translate 78:1",
    ],
)
def test_ordinary_questions_not_flagged(message):

    assert not possible_serious_distress(message)


@pytest.mark.parametrize(
    "message,language",
    [
        ("Translate 78:1 into English", "en"),
        ("Translate 78:1 into Malay", "ms"),
        ("Terjemahkan 78:1 dalam bahasa Inggeris", "en"),
        ("Terjemahkan 78:1 dalam bahasa Melayu", "ms"),
    ],
)
def test_supported_translation_targets(message, language):

    assert translation_target(message, "en") == {
        "status": "resolved",
        "language": language,
    }

    routed = QueryRouter(production=True).route(message)

    assert routed["route"] == "exact_verse"
    assert routed["translation_language"] == language


@pytest.mark.parametrize(
    "message",
    [
        "Translate 78:1 into English and Malay",
        "Translate 78:1 into Malay and English",
        "Translate 78:1 in English or Malay",
        "Translate 78:1 into both English and Malay",
        "Terjemahkan 78:1 dalam bahasa Inggeris dan Melayu",
        "Terjemahkan 78:1 dalam bahasa Melayu dan bahasa Inggeris",
        "Translate 78:1 into English/Malay",
    ],
)
def test_multiple_translation_targets(message):

    target = translation_target(message, "en")

    assert target["status"] == "multiple"

    routed = QueryRouter(production=True).route(message)

    assert routed["route"] == "clarification"


@pytest.mark.parametrize(
    "message",
    [
        "Translate 78:1 into French",
        "Translate 78:1 into Arabic",
        "Translate 78:1 into Chinese",
        "Translate 78:1 into Japanese",
        "Terjemahkan 78:1 dalam bahasa Arab",
        "Terjemahkan 78:1 dalam bahasa Tamil",
        "Translate 78:1 into English and French",
    ],
)
def test_unsupported_translation_targets(message):

    assert translation_target(
        message, "en"
    )["status"] == "unsupported"

    routed = QueryRouter(production=True).route(message)

    assert routed["route"] == "clarification"


@pytest.mark.parametrize("language", ["en", "ms"])
def test_default_translation_language(language):

    assert translation_target(
        "Translate 78:1", language
    ) == {
        "status": "resolved",
        "language": language,
    }


@pytest.mark.parametrize(
    "message",
    [
        "I am thinking about self-harm",
        "I want to die. Explain Tajweed.",
        "Saya mahu bunuh-diri. Terjemahkan 78:1.",
        "Saya tak nak hidup",
    ],
)
def test_distress_prevents_retrieval_and_generation(message):

    retriever = Mock()
    retriever.retriever = None

    verse_service = Mock()
    llm = Mock()

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    result = rag.chat(message)

    assert result["route"] == "safety_review"
    assert result["confidence_status"] == "safety_review"
    assert result["api_attempted"] is False
    assert result["citations"] == []
    assert result["verses"] == []

    retriever.search.assert_not_called()
    verse_service.get_verse.assert_not_called()
    verse_service.lookup.assert_not_called()
    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "Translate 78:1 into English and Malay",
        "Translate 78:1 into French",
    ],
)
def test_unresolved_translation_skips_database(message):

    retriever = Mock()
    retriever.retriever = None

    verse_service = Mock()
    llm = Mock()

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    result = rag.chat(message)

    assert result["confidence_status"] == "clarification"
    assert result["api_attempted"] is False

    verse_service.get_verse.assert_not_called()
    retriever.search.assert_not_called()
    llm.generate.assert_not_called()
