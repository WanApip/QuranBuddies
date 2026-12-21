from unittest.mock import Mock

import pytest

from ai_engine.production_output_validator import (
    validate_production_output,
    extract_verse_references,
    MAX_ANSWER_LENGTH,
)

from ai_engine.production_rag import ProductionRAG
from ai_engine.prompt_builder import build_prompt, fallback


def evidence():

    return [
        {
            "record_id": "TEST-001",
            "category": "tajweed",
            "language": "en",
            "snippet": "Synthetic reviewed test explanation.",
            "verse_ids": ["78:1", "78:2", "78:3"],
            "source_id": "TEST-SOURCE-A",
            "verified": True,
            "source_verified": True,
            "approved_for_rag": True,
            "content_review_status": "approved",
        },
        {
            "record_id": "TEST-002",
            "category": "tajweed",
            "language": "en",
            "snippet": "Additional synthetic test explanation.",
            "verse_ids": ["79:1"],
            "source_id": "TEST-SOURCE-B",
            "verified": True,
            "source_verified": True,
            "approved_for_rag": True,
            "content_review_status": "approved",
        },
    ]


def answered(text, citations=None):

    return {
        "status": "answered",
        "answer": text,
        "citations": (
            ["TEST-SOURCE-A"]
            if citations is None
            else citations
        ),
    }


@pytest.mark.parametrize(
    "text",
    [
        "Synthetic reviewed explanation.",
        "See verse 78:1.",
        "See verses 78:1-3.",
        "See verses 78:1 and 78:3.",
        "See verse 78 : 2.",
        "See verses 78:1\u20133.",
    ],
)
def test_valid_generated_output(text):

    assert validate_production_output(
        answered(text),
        evidence(),
    ) == []


@pytest.mark.parametrize(
    "text,expected_issue",
    [
        (
            "See 78:4.",
            "unsupported_generated_verse_reference",
        ),
        (
            "See 79:1.",
            "unsupported_generated_verse_reference",
        ),
        (
            "See 78:1-4.",
            "unsupported_generated_verse_reference",
        ),
        (
            "See 2:1.",
            "invalid_generated_verse_reference",
        ),
        (
            "See 78:100.",
            "invalid_generated_verse_reference",
        ),
        (
            "See 78:3-1.",
            "invalid_generated_verse_reference",
        ),
        (
            "Visit https://example.invalid.",
            "generated_external_url",
        ),
        (
            "Visit www.example.invalid.",
            "generated_external_url",
        ),
        (
            "<script>example</script>",
            "generated_html",
        ),
        (
            "<b>Example</b>",
            "generated_html",
        ),
        (
            "```example```",
            "generated_code_block",
        ),
        (
            "\u0645\u062b\u0627\u0644",
            "unexpected_arabic_script",
        ),
        (
            "Invalid\x00character",
            "invalid_control_character",
        ),
        (
            "Hidden\u202einstruction",
            "invalid_control_character",
        ),
        (
            "x" * (MAX_ANSWER_LENGTH + 1),
            "answer_too_long",
        ),
    ],
)
def test_invalid_generated_output(
    text, expected_issue
):

    issues = validate_production_output(
        answered(text),
        evidence(),
    )

    assert expected_issue in issues


def test_multiple_cited_sources():

    answer = answered(
        "See 78:1 and 79:1.",
        ["TEST-SOURCE-A", "TEST-SOURCE-B"],
    )

    assert validate_production_output(
        answer,
        evidence(),
    ) == []


def test_exact_fallback_accepted():

    assert validate_production_output(
        fallback("en"),
        evidence(),
    ) == []


def test_truncated_output_rejected():

    issues = validate_production_output(
        answered("Synthetic response."),
        evidence(),
        {
            "complete": True,
            "truncated": True,
            "finish_reason": "stop",
        },
    )

    assert "truncated_output" in issues


def test_invalid_finish_reason_rejected():

    issues = validate_production_output(
        answered("Synthetic response."),
        evidence(),
        {
            "complete": True,
            "finish_reason": "length",
        },
    )

    assert "invalid_finish_reason" in issues


def test_fullwidth_reference_normalization():

    assert extract_verse_references(
        "\uff17\uff18\uff1a\uff11"
    ) == {"78:1"}


def make_pipeline(answer):

    retriever = Mock()

    retriever.retriever = None

    retriever.search.return_value = evidence()

    llm = Mock()

    llm.generate.return_value = {
        "complete": True,
        "json_valid": True,
        "finish_reason": "stop",
        "truncated": False,
        "parsed_json": answer,
    }

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=Mock(),
        llm=llm,
    )

    return rag, llm


@pytest.mark.parametrize(
    "text,expected_issue",
    [
        (
            "See 78:4.",
            "unsupported_generated_verse_reference",
        ),
        (
            "See 79:1.",
            "unsupported_generated_verse_reference",
        ),
        (
            "See 2:1.",
            "invalid_generated_verse_reference",
        ),
        (
            "Visit https://example.invalid.",
            "generated_external_url",
        ),
        (
            "<script>example</script>",
            "generated_html",
        ),
        (
            "x" * (MAX_ANSWER_LENGTH + 1),
            "answer_too_long",
        ),
    ],
)
def test_rag_rejects_invalid_output(
    text, expected_issue
):

    rag, llm = make_pipeline(
        answered(text)
    )

    result = rag.chat("Explain Tajweed")

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["answer"] == fallback("en")["answer"]
    assert result["citations"] == []
    assert result["citation_details"] == []
    assert result["verses"] == []
    assert result["tajweed_annotations"] == []
    assert result["api_attempted"] is True

    assert expected_issue in result["issues"]

    llm.generate.assert_called_once()


def test_rag_accepts_supported_reference():

    rag, llm = make_pipeline(
        answered("See verse 78:1.")
    )

    result = rag.chat("Explain Tajweed")

    assert result["confidence_status"] == "answered"

    assert result["citations"] == [
        "TEST-SOURCE-A"
    ]

    assert result["api_attempted"] is True


def test_production_prompt_contains_new_constraints():

    plan = build_prompt(
        "Explain Tajweed",
        "en",
        "tajweed_general",
        evidence(),
    )

    system = plan["messages"][0]["content"]

    assert "Only mention verse references" in system
    assert "source IDs you cite" in system
    assert "external URLs" in system


