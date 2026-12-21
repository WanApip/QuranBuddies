import json
from unittest.mock import Mock

import pytest

from ai_engine.production_rag import ProductionRAG


def make_evidence(emotion_id="worry", language="en"):

    return {
        "record_id": "TEST-EMOTION-001",
        "category": "emotion",
        "emotion_id": emotion_id,
        "mapping_id": {
            "fear": "EMO-FEA-001",
            "sadness": "EMO-SAD-001",
            "worry": "EMO-WOR-001",
            "happiness": "EMO-HAP-001",
        }[emotion_id],
        "language": language,
        "snippet": "Synthetic evidence for pipeline testing.",
        "verse_ids": ["78:1"],
        "source_id": "TEST-EMOTION-SOURCE",
        "source_title": "Synthetic test source",
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
        "approved_for_rag": True,
        "score": 0.85,
    }


def make_pipeline(records, language="en"):

    retriever = Mock()
    retriever.retriever = None
    retriever.search.return_value = records

    verse_service = Mock()

    llm = Mock()

    answer = (
        "Synthetic grounded response."
        if language == "en"
        else "Jawapan sintetik berdasarkan bukti."
    )

    llm.generate.return_value = {
        "complete": True,
        "json_valid": True,
        "parsed_json": {
            "status": "answered",
            "answer": answer,
            "citations": ["TEST-EMOTION-SOURCE"],
        },
    }

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    return rag, retriever, verse_service, llm


@pytest.mark.parametrize(
    "question, language, emotion_id",
    [
        ("I feel sad", "en", "sadness"),
        ("Saya rasa sedih", "ms", "sadness"),
        ("I am afraid", "en", "fear"),
        ("Saya rasa takut", "ms", "fear"),
        ("I am worried", "en", "worry"),
        ("Saya rasa risau", "ms", "worry"),
        ("I feel happy", "en", "happiness"),
        ("Saya rasa gembira", "ms", "happiness"),
    ],
)
def test_authorized_emotion_response(
    question, language, emotion_id
):

    evidence = make_evidence(emotion_id, language)

    rag, retriever, verse_service, llm = make_pipeline(
        [evidence], language
    )

    result = rag.chat(question)

    assert result["intent"] == "emotion"
    assert result["route"] == "semantic"
    assert result["detected_language"] == language
    assert result["confidence_status"] == "answered"
    assert result["api_attempted"] is True

    assert result["citations"] == [
        "TEST-EMOTION-SOURCE"
    ]

    assert result["citation_details"]
    assert result["evidence_source_ids"] == [
        "TEST-EMOTION-SOURCE"
    ]

    options = retriever.search.call_args.kwargs

    assert options["category"] == "emotion"
    assert options["language"] == language
    assert options["emotion_id"] == emotion_id

    llm.generate.assert_called_once()
    verse_service.lookup.assert_not_called()

    messages = llm.generate.call_args.args[0]
    payload = json.loads(messages[1]["content"])

    assert payload["intent"] == "emotion"
    assert len(payload["evidence"]) == 1

    assert payload["evidence"][0]["snippet"] == (
        evidence["snippet"]
    )


@pytest.mark.parametrize(
    "field, value",
    [
        ("emotion_id", "sadness"),
        ("verified", False),
        ("source_verified", False),
        ("content_review_status", "pending"),
        ("approved_for_rag", False),
        ("language", "ms"),
        ("category", "story"),
        ("source_id", ""),
        ("verse_ids", ["2:1"]),
        ("snippet", ""),
    ],
)
def test_rejects_unsafe_emotion_evidence(field, value):

    evidence = make_evidence()
    evidence[field] = value

    rag, retriever, verse_service, llm = make_pipeline(
        [evidence]
    )

    result = rag.chat("I am worried")

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["citations"] == []
    assert result["api_attempted"] is False

    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "question",
    [
        "I feel sad and worried",
        "Saya takut dan sedih",
        "I am not sad",
        "Saya rasa marah",
    ],
)
def test_unresolved_emotion_skips_retrieval(question):

    rag, retriever, verse_service, llm = make_pipeline(
        [make_evidence()]
    )

    result = rag.chat(question)

    assert result["route"] == "clarification"
    assert result["api_attempted"] is False

    retriever.search.assert_not_called()
    llm.generate.assert_not_called()


def test_empty_authorized_emotion_evidence():

    rag, retriever, verse_service, llm = make_pipeline([])

    result = rag.chat("I am worried")

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["citations"] == []

    llm.generate.assert_not_called()


def test_mixed_authorized_and_rejected_evidence():

    allowed = make_evidence()

    rejected = make_evidence("sadness")
    rejected["record_id"] = "TEST-REJECTED"
    rejected["source_id"] = "TEST-REJECTED-SOURCE"
    rejected["snippet"] = "Rejected synthetic evidence."

    rag, retriever, verse_service, llm = make_pipeline(
        [rejected, allowed]
    )

    result = rag.chat("I am worried")

    assert result["confidence_status"] == "answered"

    assert result["citations"] == [
        "TEST-EMOTION-SOURCE"
    ]

    messages = llm.generate.call_args.args[0]
    payload = json.loads(messages[1]["content"])

    assert len(payload["evidence"]) == 1

    assert payload["evidence"][0]["record_id"] == (
        allowed["record_id"]
    )


def test_unknown_llm_citation_is_rejected():

    rag, retriever, verse_service, llm = make_pipeline(
        [make_evidence()]
    )

    llm.generate.return_value["parsed_json"]["citations"] = [
        "INVENTED-SOURCE"
    ]

    result = rag.chat("I am worried")

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["citations"] == []
    assert result["api_attempted"] is True
    assert "unknown_source_id" in result["issues"]


def test_malformed_llm_output_is_rejected():

    rag, retriever, verse_service, llm = make_pipeline(
        [make_evidence()]
    )

    llm.generate.return_value = {
        "complete": False,
        "json_valid": False,
    }

    result = rag.chat("I am worried")

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["citations"] == []
    assert result["api_attempted"] is True
