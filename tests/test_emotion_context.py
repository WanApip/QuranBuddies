from copy import deepcopy
from collections import Counter

import pytest

from ai_engine.emotion_context import (
    MAPPING_POLICY,
    detect_context,
    filter_contextual_evidence,
)


def candidates(emotion):

    return [
        {
            "record_id": mapping_id + "-TEST",
            "category": "emotion",
            "emotion_id": emotion,
            "mapping_id": mapping_id,
            "snippet": "Synthetic contextual evidence.",
            "language": "en",
            "verified": False,
            "approved_for_rag": False,
        }

        for mapping_id, (label, _) in MAPPING_POLICY.items()

        if label == emotion
    ]


@pytest.mark.parametrize(
    "question,emotion,expected",
    [
        ("I am afraid", "fear", 1),
        ("Saya rasa takut", "fear", 1),

        ("I fear accountability before Allah",
         "fear", 4),

        ("Saya takut kepada Allah",
         "fear", 4),

        ("I feel panic and fear of Allah",
         "fear", 1),

        ("Saya panik dan takut kepada Allah",
         "fear", 1),

        ("I feel sad", "sadness", 4),
        ("Saya rasa sedih", "sadness", 4),

        ("I feel sad and seek spiritual peace",
         "sadness", 5),

        ("Saya sedih dan mencari ketenangan rohani",
         "sadness", 5),

        ("I am worried", "worry", 3),
        ("Saya rasa risau", "worry", 3),

        ("I am worried about a decision",
         "worry", 4),

        ("Saya risau tentang keputusan",
         "worry", 4),

        ("I feel happy", "happiness", 3),
        ("Saya rasa gembira", "happiness", 3),

        ("I feel happy about giving charity",
         "happiness", 4),

        ("Saya gembira kerana bersedekah",
         "happiness", 4),
    ],
)
def test_contextual_filter(
    question, emotion, expected
):

    records = candidates(emotion)

    result = filter_contextual_evidence(
        question, emotion, records
    )

    assert len(result["selected"]) == expected

    assert (
        len(result["selected"])
        + len(result["rejected"])
        == 6
    )


def test_unknown_mapping_rejected():

    row = candidates("fear")[0]

    row["mapping_id"] = "UNKNOWN"

    result = filter_contextual_evidence(
        "I am afraid",
        "fear",
        [row],
    )

    assert result["selected"] == []
    assert result["rejected"][0]["reason"] == "unknown_mapping"


def test_wrong_emotion_rejected():

    result = filter_contextual_evidence(
        "I am afraid",
        "fear",
        candidates("sadness"),
    )

    assert result["selected"] == []


def test_mapping_emotion_mismatch_rejected():

    row = candidates("fear")[0]

    row["mapping_id"] = "EMO-SAD-001"

    result = filter_contextual_evidence(
        "I am afraid", "fear", [row]
    )

    assert result["selected"] == []

    assert result["rejected"][0]["reason"] == (
        "mapping_emotion_mismatch"
    )


def test_nonemotion_category_rejected():

    row = candidates("fear")[0]

    row["category"] = "story"

    result = filter_contextual_evidence(
        "I am afraid", "fear", [row]
    )

    assert result["selected"] == []


def test_negated_context_not_selected():

    result = detect_context(
        "I am sad but do not seek spiritual peace"
    )

    assert "spiritual_peace" not in result["contexts"]


def test_empty_evidence():

    result = filter_contextual_evidence(
        "I am afraid", "fear", []
    )

    assert result["selected"] == []
    assert result["rejected"] == []


def test_original_records_not_modified():

    records = candidates("sadness")

    original = deepcopy(records)

    filter_contextual_evidence(
        "I feel sad", "sadness", records
    )

    assert records == original


def test_ranking_order_preserved():

    records = list(reversed(candidates("sadness")))

    result = filter_contextual_evidence(
        "I feel sad", "sadness", records
    )

    expected = [
        row["record_id"]
        for row in records
        if MAPPING_POLICY[row["mapping_id"]][1] is None
    ]

    actual = [
        row["record_id"]
        for row in result["selected"]
    ]

    assert actual == expected


def test_approval_flags_not_changed():

    result = filter_contextual_evidence(
        "I feel sad",
        "sadness",
        candidates("sadness"),
    )

    assert all(
        row["verified"] is False
        and row["approved_for_rag"] is False

        for row in result["selected"]
    )


def test_invalid_emotion_rejected():

    with pytest.raises(ValueError):

        filter_contextual_evidence(
            "I feel angry", "anger", []
        )


def test_policy_covers_all_mapping_groups():

    assert len(MAPPING_POLICY) == 24

    distribution = Counter(
        emotion
        for emotion, _ in MAPPING_POLICY.values()
    )

    assert distribution == {
        "fear": 6,
        "sadness": 6,
        "worry": 6,
        "happiness": 6,
    }


def test_no_contextually_eligible_evidence():

    rows = [
        row
        for row in candidates("fear")
        if row["mapping_id"] in {
            "EMO-FEA-004",
            "EMO-FEA-005",
            "EMO-FEA-006",
        }
    ]

    result = filter_contextual_evidence(
        "I am afraid", "fear", rows
    )

    assert result["selected"] == []
    assert len(result["rejected"]) == 3
