import json
from unittest.mock import Mock

import pytest

from ai_engine.production_rag import ProductionRAG
from ai_engine.emotion_context import MAPPING_POLICY


GENERAL_MAPPINGS = {
    "fear": "EMO-FEA-001",
    "sadness": "EMO-SAD-001",
    "worry": "EMO-WOR-001",
    "happiness": "EMO-HAP-001",
}


def evidence(mapping_id, language="en", **overrides):

    emotion_id = MAPPING_POLICY[mapping_id][0]

    row = {
        "record_id": "TEST-" + mapping_id,
        "mapping_id": mapping_id,
        "category": "emotion",
        "emotion_id": emotion_id,
        "language": language,
        "snippet": "Synthetic evidence for " + mapping_id,
        "verse_ids": ["78:1"],
        "source_id": "TEST-SOURCE",
        "source_title": "Synthetic test source",
        "verified": True,
        "source_verified": True,
        "approved_for_rag": True,
        "content_review_status": "approved",
        "score": 0.85,
    }

    row.update(overrides)

    return row


def pipeline(records, language="en", top_k=3):

    retriever = Mock()
    retriever.retriever = None
    retriever.search.return_value = records

    llm = Mock()

    llm.generate.return_value = {
        "complete": True,
        "json_valid": True,
        "parsed_json": {
            "status": "answered",
            "answer": (
                "Synthetic response."
                if language == "en"
                else "Jawapan sintetik."
            ),
            "citations": ["TEST-SOURCE"],
        },
    }

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=Mock(),
        llm=llm,
        top_k=top_k,
    )

    return rag, retriever, llm


def prompted_ids(llm):

    messages = llm.generate.call_args.args[0]

    payload = json.loads(messages[1]["content"])

    return [
        row["record_id"]
        for row in payload["evidence"]
    ]


def assert_abstention(result, llm):

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["route"] != "error"
    assert result["citations"] == []
    assert result["api_attempted"] is False

    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "question, language, emotion",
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
def test_general_context_remains_supported(
    question, language, emotion
):

    allowed = evidence(
        GENERAL_MAPPINGS[emotion],
        language,
    )

    rag, retriever, llm = pipeline(
        [allowed], language
    )

    result = rag.chat(question)

    assert result["confidence_status"] == "answered"
    assert result["intent"] == "emotion"
    assert result["api_attempted"] is True

    assert prompted_ids(llm) == [
        allowed["record_id"]
    ]

    llm.generate.assert_called_once()

    messages = llm.generate.call_args.args[0]

    assert (
        "Preserve all contextual limitations"
        in messages[0]["content"]
    )


@pytest.mark.parametrize(
    "question, language",
    [
        ("I am afraid", "en"),
        ("Saya rasa takut", "ms"),
    ],
)
def test_religious_accountability_excluded_for_general_fear(
    question, language
):

    records = [
        evidence(mapping_id, language)

        for mapping_id in [
            "EMO-FEA-004",
            "EMO-FEA-005",
            "EMO-FEA-006",
        ]
    ]

    rag, retriever, llm = pipeline(
        records, language
    )

    result = rag.chat(question)

    assert_abstention(result, llm)

    assert (
        "no_contextually_eligible_evidence"
        in result["issues"]
    )


@pytest.mark.parametrize(
    "question, language",
    [
        ("I am afraid", "en"),
        ("Saya rasa takut", "ms"),
    ],
)
def test_contextual_filter_runs_before_top_k(
    question, language
):

    restricted = evidence(
        "EMO-FEA-004",
        language,
        score=0.99,
    )

    allowed = evidence(
        "EMO-FEA-001",
        language,
        score=0.75,
    )

    rag, retriever, llm = pipeline(
        [restricted, allowed],
        language,
        top_k=1,
    )

    result = rag.chat(question)

    assert result["confidence_status"] == "answered"

    assert prompted_ids(llm) == [
        allowed["record_id"]
    ]

    assert restricted["record_id"] not in (
        prompted_ids(llm)
    )


@pytest.mark.parametrize(
    "question, language",
    [
        ("I am afraid", "en"),
        ("Saya rasa takut", "ms"),
    ],
)
def test_context_filter_cannot_override_authorization(
    question, language
):

    unapproved = evidence(
        "EMO-FEA-001",
        language,
        approved_for_rag=False,
    )

    restricted = evidence(
        "EMO-FEA-004",
        language,
    )

    rag, retriever, llm = pipeline(
        [unapproved, restricted],
        language,
    )

    result = rag.chat(question)

    assert_abstention(result, llm)


def test_unknown_mapping_never_reaches_llm():

    row = evidence("EMO-FEA-001")

    row["mapping_id"] = "UNKNOWN-MAPPING"

    rag, retriever, llm = pipeline([row])

    result = rag.chat("I am afraid")

    assert_abstention(result, llm)


@pytest.mark.parametrize(
    "question, language",
    [
        (
            "I feel sad and seek spiritual peace",
            "en",
        ),
        (
            "Saya sedih dan mencari ketenangan rohani",
            "ms",
        ),
    ],
)
def test_explicit_context_retains_matching_evidence(
    question, language
):

    allowed = evidence(
        "EMO-SAD-005",
        language,
    )

    restricted = evidence(
        "EMO-SAD-006",
        language,
    )

    rag, retriever, llm = pipeline(
        [restricted, allowed],
        language,
    )

    result = rag.chat(question)

    assert result["confidence_status"] == "answered"

    assert prompted_ids(llm) == [
        allowed["record_id"]
    ]
