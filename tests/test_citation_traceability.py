from copy import deepcopy
from unittest.mock import Mock

import pytest

from ai_engine.citation_traceability import build_citation_details
from ai_engine.production_rag import ProductionRAG
from ai_engine.prompt_builder import fallback


def evidence(
    record_id="TEST-001",
    source_id="TEST-SOURCE-A",
    verse_ids=None,
    **overrides,
):

    row = {
        "record_id": record_id,
        "source_id": source_id,
        "source_title": "Synthetic test source",
        "source_url": "https://example.invalid/source",
        "source_attribution": "Synthetic attribution",
        "category": "tajweed",
        "language": "en",
        "snippet": "Synthetic reviewed explanation.",
        "verse_ids": (
            ["78:1"]
            if verse_ids is None
            else verse_ids
        ),
        "verified": True,
        "source_verified": True,
        "approved_for_rag": True,
        "content_review_status": "approved",
    }

    row.update(overrides)

    return row


def test_single_source_traceability():

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        [evidence()],
    )

    assert len(result) == 1

    assert result[0]["source_id"] == "TEST-SOURCE-A"
    assert result[0]["record_ids"] == ["TEST-001"]
    assert result[0]["verse_ids"] == ["78:1"]


def test_multiple_records_from_same_source():

    rows = [
        evidence("TEST-001", verse_ids=["78:1"]),
        evidence("TEST-002", verse_ids=["78:2"]),
    ]

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        rows,
    )

    assert len(result) == 1

    assert result[0]["record_ids"] == [
        "TEST-001", "TEST-002"
    ]

    assert result[0]["verse_ids"] == [
        "78:1", "78:2"
    ]


def test_duplicate_references_removed():

    rows = [
        evidence(verse_ids=["78:1", "78:1"]),
        evidence(verse_ids=["78:1", "78:2"]),
    ]

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        rows,
    )

    assert result[0]["record_ids"] == ["TEST-001"]
    assert result[0]["verse_ids"] == ["78:1", "78:2"]


def test_numeric_verse_order_preserved():

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        [
            evidence(
                verse_ids=[
                    "114:1",
                    "78:10",
                    "78:2",
                    "78:1",
                ]
            )
        ],
    )

    assert result[0]["verse_ids"] == [
        "78:1",
        "78:2",
        "78:10",
        "114:1",
    ]


def test_uncited_source_excluded():

    rows = [
        evidence(),
        evidence("TEST-002", "TEST-SOURCE-B"),
    ]

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        rows,
    )

    assert len(result) == 1

    assert result[0]["source_id"] == "TEST-SOURCE-A"


def test_citation_order_preserved():

    rows = [
        evidence(),
        evidence("TEST-002", "TEST-SOURCE-B"),
    ]

    result = build_citation_details(
        ["TEST-SOURCE-B", "TEST-SOURCE-A"],
        rows,
    )

    assert [
        row["source_id"]
        for row in result
    ] == [
        "TEST-SOURCE-B",
        "TEST-SOURCE-A",
    ]


def test_unknown_source_not_invented():

    result = build_citation_details(
        ["INVENTED-SOURCE"],
        [evidence()],
    )

    assert result == []


def test_duplicate_citation_ids_removed():

    result = build_citation_details(
        ["TEST-SOURCE-A", "TEST-SOURCE-A"],
        [evidence()],
    )

    assert len(result) == 1


def test_empty_citations():

    assert build_citation_details(
        [],
        [evidence()],
    ) == []


def test_invalid_verse_references_excluded():

    row = evidence(
        verse_ids=[
            "78:1",
            "2:1",
            "78:999",
            "invalid",
            None,
        ]
    )

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        [row],
    )

    assert result[0]["verse_ids"] == ["78:1"]


def test_existing_metadata_fields_preserved():

    result = build_citation_details(
        ["TEST-SOURCE-A"],
        [evidence()],
    )[0]

    assert result["title"] == "Synthetic test source"

    assert result["url"] == (
        "https://example.invalid/source"
    )

    assert result["attribution"] == (
        "Synthetic attribution"
    )


def test_original_evidence_not_modified():

    rows = [evidence()]

    original = deepcopy(rows)

    build_citation_details(
        ["TEST-SOURCE-A"],
        rows,
    )

    assert rows == original


def make_pipeline(rows, answer):

    retriever = Mock()
    retriever.retriever = None
    retriever.search.return_value = rows

    verse_service = Mock()
    verse_service.lookup.return_value = rows
    verse_service.get_verse.return_value = None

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
        verse_service=verse_service,
        llm=llm,
    )

    return rag, retriever, verse_service, llm


def answered(citations):

    return {
        "status": "answered",
        "answer": "Synthetic reviewed response.",
        "citations": citations,
    }


def test_production_semantic_citation_traceability():

    rows = [
        evidence("TEST-001", verse_ids=["78:1"]),
        evidence("TEST-002", verse_ids=["78:2"]),
    ]

    rag, _, _, _ = make_pipeline(
        rows,
        answered(["TEST-SOURCE-A"]),
    )

    result = rag.chat("Explain Tajweed")

    assert result["confidence_status"] == "answered"

    details = result["citation_details"]

    assert len(details) == 1

    assert details[0]["record_ids"] == [
        "TEST-001", "TEST-002"
    ]

    assert details[0]["verse_ids"] == [
        "78:1", "78:2"
    ]


def test_exact_tajweed_abstention_returns_no_content():

    rag, _, verse_service, llm = make_pipeline(
        [evidence()],
        fallback("en"),
    )

    result = rag.chat(
        "Explain Tajweed for 78:1"
    )

    assert result["confidence_status"] == (
        "insufficient_evidence"
    )

    assert result["route"] == "exact_verse"
    assert result["citations"] == []
    assert result["citation_details"] == []
    assert result["verses"] == []
    assert result["tajweed_annotations"] == []
    assert result["api_attempted"] is True

    verse_service.get_verse.assert_not_called()

    llm.generate.assert_called_once()



def test_exact_tajweed_only_returns_cited_annotations():

    from test_tajweed_authorization import fixture

    from ai_engine.tajweed_authorization import (
        build_annotation_evidence,
        build_display_annotation,
    )

    first = fixture()
    second = fixture()

    for row, annotation_id, source_id in [
        (first, "ANN-001", "TEST-SOURCE-A"),
        (second, "ANN-002", "TEST-SOURCE-B"),
    ]:

        row["annotation_id"] = annotation_id

        row["original_record_json"][
            "annotation_id"
        ] = annotation_id

        row["source_id"] = source_id

        row["rule_source_id"] = source_id

    rows = [
        build_annotation_evidence(first, "78:1", "en"),
        build_annotation_evidence(second, "78:1", "en"),
    ]

    assert all(row is not None for row in rows)

    rag, _, verse_service, _ = make_pipeline(
        rows,
        answered(["TEST-SOURCE-A"]),
    )

    verse_service.get_verse.return_value = {
        "verse_id": "78:1",
        "arabic_text": first["arabic_text"],
        "arabic_text_sha256": first["arabic_text_sha256"],
        "text_edition": first["text_edition"],
        "text_version": first["text_version"],
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
    }

    verse_service.get_annotations.return_value = [
        build_display_annotation(first, "78:1"),
        build_display_annotation(second, "78:1"),
    ]

    result = rag.chat(
        "Explain Tajweed for 78:1"
    )

    assert result["confidence_status"] == "answered"

    assert [
        row["annotation_id"]
        for row in result["tajweed_annotations"]
    ] == ["ANN-001"]

    assert result["citation_details"][0][
        "record_ids"
    ] == ["ANN-001"]

    annotation = result["tajweed_annotations"][0]

    assert annotation["approved_for_public_display"] is True

    assert annotation["offset_unit"] == "utf16"


def approved_verse():

    return {
        "verse_id": "78:1",
        "arabic_text": "SYNTHETIC ARABIC TEST",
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
                "translation_text": "Synthetic translation.",
                "source_id": "TEST-EN",
                "source_title": "Synthetic translation source",
                "verified": 1,
                "source_verified": 1,
                "content_review_status": "approved",
            }
        },
    }


@pytest.mark.parametrize(
    "question,expected_sources",
    [
        ("Read verse 78:1", ["TEST-AR"]),
        ("Translate 78:1", ["TEST-AR", "TEST-EN"]),
    ],
)
def test_exact_response_citation_references(
    question, expected_sources
):

    rag, retriever, verse_service, llm = make_pipeline(
        [],
        fallback("en"),
    )

    verse_service.get_verse.return_value = (
        approved_verse()
    )

    result = rag.chat(question)

    assert result["confidence_status"] == "answered"

    assert result["citations"] == expected_sources

    assert len(result["citation_details"]) == (
        len(expected_sources)
    )

    for detail in result["citation_details"]:

        assert detail["verse_ids"] == ["78:1"]

    assert result["api_attempted"] is False

    retriever.search.assert_not_called()
    llm.generate.assert_not_called()


def test_missing_optional_source_metadata():

    row = {
        "source_id": "TEST-SOURCE",
        "verse_ids": ["78:1"],
    }

    result = build_citation_details(
        ["TEST-SOURCE"],
        [row],
    )

    assert result == [{
        "source_id": "TEST-SOURCE",
        "title": None,
        "url": None,
        "attribution": None,
        "record_ids": [],
        "verse_ids": ["78:1"],
    }]
