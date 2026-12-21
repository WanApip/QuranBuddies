import json
from unittest.mock import Mock

import pytest

from ai_engine.production_rag import ProductionRAG
from ai_engine.prompt_builder import fallback
from ai_engine.llm_client import LLMError
from ai_engine.conversation_context import Context


def evidence(language="en"):

    return {
        "record_id": "TEST-001",
        "source_id": "TEST-SOURCE",
        "category": "tajweed",
        "language": language,
        "snippet": "PRIVATE_SYNTHETIC_EVIDENCE",
        "verse_ids": ["78:1"],
        "verified": True,
        "source_verified": True,
        "approved_for_rag": True,
        "content_review_status": "approved",
    }


def pipeline(language="en", records=None):

    rows = (
        [evidence(language)]
        if records is None
        else records
    )

    retriever = Mock()
    retriever.retriever = None
    retriever.search.return_value = rows

    verse_service = Mock()
    verse_service.lookup.return_value = rows

    llm = Mock()

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    return rag, retriever, verse_service, llm


@pytest.mark.parametrize(
    "error_type",
    [
        LLMError,
        TimeoutError,
        ConnectionError,
        RuntimeError,
    ],
)
@pytest.mark.parametrize(
    "question, language",
    [
        ("Explain Tajweed", "en"),
        ("Apakah maksud Ikhfa?", "ms"),
    ],
)
def test_generation_failure_returns_safe_fallback(
    error_type,
    question,
    language,
):

    rag, _, _, llm = pipeline(language)

    llm.generate.side_effect = error_type(
        "PRIVATE_PROVIDER_DETAIL"
    )

    context = Context()

    result = rag.chat(
        question,
        context=context,
    )

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["route"] == "semantic"
    assert result["intent"] == "tajweed_general"
    assert result["detected_language"] == language

    assert result["answer"] == (
        fallback(language)["answer"]
    )

    assert result["api_attempted"] is True
    assert result["citations"] == []
    assert result["citation_details"] == []
    assert result["verses"] == []
    assert result["tajweed_annotations"] == []

    assert result["issues"] == [
        "llm_generation_failed"
    ]

    serialized = json.dumps(result)

    assert "PRIVATE_PROVIDER_DETAIL" not in serialized
    assert "PRIVATE_SYNTHETIC_EVIDENCE" not in serialized

    assert context.topic == ""

    llm.generate.assert_called_once()


def test_exact_tajweed_generation_failure():

    rag, retriever, verse_service, llm = pipeline()

    llm.generate.side_effect = LLMError(
        "PRIVATE_PROVIDER_DETAIL"
    )

    result = rag.chat(
        "Explain Tajweed for 78:1"
    )

    assert result["route"] == "exact_verse"

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["api_attempted"] is True
    assert result["citations"] == []
    assert result["verses"] == []
    assert result["tajweed_annotations"] == []

    retriever.search.assert_not_called()
    verse_service.get_verse.assert_not_called()
    llm.generate.assert_called_once()


def test_no_evidence_never_attempts_generation():

    rag, _, _, llm = pipeline(records=[])

    result = rag.chat("Explain Tajweed")

    assert result["api_attempted"] is False

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    llm.generate.assert_not_called()


def test_retrieval_failure_not_generation_failure():

    rag, retriever, _, llm = pipeline()

    retriever.search.side_effect = RuntimeError(
        "PRIVATE_DATABASE_DETAIL"
    )

    result = rag.chat("Explain Tajweed")

    assert result["route"] == "error"
    assert result["api_attempted"] is False
    assert result["citations"] == []

    assert "PRIVATE_DATABASE_DETAIL" not in (
        json.dumps(result)
    )

    llm.generate.assert_not_called()


def test_successful_request_after_provider_failure():

    rag, _, _, llm = pipeline()

    llm.generate.side_effect = [
        LLMError("PRIVATE_PROVIDER_DETAIL"),
        {
            "complete": True,
            "json_valid": True,
            "finish_reason": "stop",
            "truncated": False,
            "parsed_json": {
                "status": "answered",
                "answer": "Synthetic reviewed response.",
                "citations": ["TEST-SOURCE"],
            },
        },
    ]

    first = rag.chat("Explain Tajweed")

    second = rag.chat("Explain Tajweed")

    assert first["confidence_status"] == (
        "insufficient_evidence"
    )

    assert second["confidence_status"] == "answered"

    assert first["api_attempted"] is True
    assert second["api_attempted"] is True

    assert second["citations"] == [
        "TEST-SOURCE"
    ]

    assert llm.generate.call_count == 2
