"""Offline B0/B1/B2 staging retrieval comparison."""

import hashlib
import json
import math
import time

from pathlib import Path

from ai_engine.chroma_store import (
    ChromaStore,
    STAGING_COLLECTION,
    VERIFIED_COLLECTION,
)

from ai_engine.embeddings import E5EmbeddingModel

from ai_engine.emotion_classifier import EmotionClassifier

from ai_engine.emotion_context import (
    filter_contextual_evidence,
    POLICY_VERSION,
)


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "evaluation" / "integration"

BASELINES = [
    OUTPUT / "emotion_baseline_B0.json",
    OUTPUT / "emotion_comparison_B0_B1.json",
]

EXPECTED_HASHES = [
    "3a4029c1ef0345d92110d148fed8970c43249e7b1cd8da066145a350a7a39d1b",
    "ab4267d107a243797eeedeb71df6d628cd4836431b49120440eac897a078ce6d",
]

CASES = [
    (
        "What is ikhfa in Tajweed?",
        "tajweed", "en", None, "KB-TAJ-005"
    ),
    (
        "Apakah maksud ikhfa dalam ilmu tajwid?",
        "tajweed", "ms", None, "KB-TAJ-005"
    ),
    (
        "Tell me about the People of the Elephant.",
        "story", "en", None, "KB-ST-001"
    ),
    (
        "Ceritakan tentang tentera bergajah.",
        "story", "ms", None, "KB-ST-001"
    ),
    (
        "I feel sad and need comfort.",
        "emotion", "en", "sadness", None
    ),
    (
        "Saya berasa sedih dan memerlukan ketenangan.",
        "emotion", "ms", "sadness", None
    ),
    (
        "I feel afraid and need reassurance.",
        "emotion", "en", "fear", None
    ),
    (
        "Saya berasa takut dan memerlukan kekuatan.",
        "emotion", "ms", "fear", None
    ),
    (
        "I am worried about my future.",
        "emotion", "en", "worry", None
    ),
    (
        "Saya risau tentang masa depan.",
        "emotion", "ms", "worry", None
    ),
    (
        "I feel happy and grateful.",
        "emotion", "en", "happiness", None
    ),
    (
        "Saya berasa gembira dan bersyukur.",
        "emotion", "ms", "happiness", None
    ),
]


def fingerprint(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def validate_baselines():

    for path, expected in zip(
        BASELINES, EXPECTED_HASHES
    ):

        actual = fingerprint(path)

        if actual != expected:
            raise RuntimeError(
                f"Baseline fingerprint changed: {path}"
            )

        print("PASS: Preserved baseline", path.name)


def retrieve(
    collection,
    vector,
    category,
    language,
    emotion_id=None,
):

    where = {
        "$and": [
            {
                "record_type": {
                    "$eq": "knowledge_record"
                }
            },
            {
                "category": {
                    "$eq": category
                }
            },
            {
                "language_code": {
                    "$eq": language
                }
            },
        ]
    }

    if emotion_id is not None:

        where["$and"].append({
            "emotion_id": {
                "$eq": emotion_id
            }
        })

    started = time.perf_counter()

    available = collection.get(
        where=where,
        include=["metadatas"],
    )

    count = len(available["ids"])

    if count == 0:
        return [], 0.0

    response = collection.query(
        query_embeddings=[vector],
        n_results=count,
        where=where,
        include=[
            "documents",
            "metadatas",
            "distances",
        ],
    )

    rows = []

    for document, metadata, distance in zip(
        response["documents"][0],
        response["metadatas"][0],
        response["distances"][0],
    ):

        assert metadata["verified"] is False
        assert metadata["approved_for_rag"] is False
        assert metadata["category"] == category
        assert metadata["language_code"] == language

        score = 1.0 - float(distance)

        assert math.isfinite(score)

        rows.append({
            "record_id": metadata["record_id"],
            "category": metadata["category"],
            "language": metadata["language_code"],
            "emotion_id": metadata.get("emotion_id"),
            "mapping_id": metadata.get("mapping_id"),
            "source_id": metadata["source_id"],
            "verse_ids": json.loads(
                metadata["verse_ids_json"]
            ),
            "snippet": document,
            "score": score,
            "verified": False,
            "approved_for_rag": False,
        })

    elapsed = (
        time.perf_counter() - started
    ) * 1000

    return rows, round(elapsed, 3)


def alignment(row, emotion_id, expected_prefix):

    if row is None:
        return False

    if emotion_id is not None:

        return row["emotion_id"] == emotion_id

    return row["record_id"].startswith(
        expected_prefix + "-"
    )


def metrics(details, configuration):

    emotion_cases = [
        item for item in details
        if item["category"] == "emotion"
    ]

    rank_one = sum(
        item[configuration]["rank_one_alignment"]
        for item in details
    )

    emotion_rank_one = sum(
        item[configuration]["rank_one_alignment"]
        for item in emotion_cases
    )

    emotion_top_three = sum(
        item[configuration]["top_three_alignment"]
        for item in emotion_cases
    )

    emotion_policy_rank_one = sum(
        item[configuration]["policy_rank_one"]
        for item in emotion_cases
    )

    emotion_policy_candidates = sum(
        item[configuration]["policy_top_three_count"]
        for item in emotion_cases
    )

    emotion_returned = sum(
        len(item[configuration]["top_three"])
        for item in emotion_cases
    )

    covered = sum(
        bool(item[configuration]["top_three"])
        for item in details
    )

    total_ms = sum(
        item[configuration]["retrieval_ms"]
        for item in details
    )

    return {
        "rank_one_alignment": rank_one,
        "total_cases": len(details),
        "emotion_rank_one_alignment": emotion_rank_one,
        "emotion_top_three_label_hit": emotion_top_three,
        "emotion_cases": len(emotion_cases),
        "emotion_policy_rank_one": emotion_policy_rank_one,
        "emotion_policy_top_three_count": (
            emotion_policy_candidates
        ),
        "emotion_top_three_returned": emotion_returned,
        "coverage": covered,
        "mean_retrieval_ms": round(
            total_ms / len(details), 3
        ),
    }


def evaluate_rows(
    rows,
    question,
    emotion_id,
    expected_prefix,
    elapsed,
):

    top = rows[:3]

    policy_ids = set()

    if emotion_id is not None:

        contextual = filter_contextual_evidence(
            question,
            emotion_id,
            top,
        )

        policy_ids = {
            row["record_id"]
            for row in contextual["selected"]
        }

    return {
        "candidate_count": len(rows),

        "top_three": top,

        "rank_one_alignment": alignment(
            top[0] if top else None,
            emotion_id,
            expected_prefix,
        ),

        "top_three_alignment": any(
            alignment(
                row,
                emotion_id,
                expected_prefix,
            )
            for row in top
        ),

        "policy_rank_one": bool(
            top
            and top[0]["record_id"] in policy_ids
        ),

        "policy_top_three_count": len(policy_ids),

        "retrieval_ms": elapsed,
    }


def main():

    validate_baselines()

    output_path = (
        OUTPUT
        / "emotion_comparison_B0_B1_B2.json"
    )

    if output_path.exists():

        raise FileExistsError(
            f"Result already exists: {output_path}"
        )

    store = ChromaStore()

    staging = store.client.get_collection(
        STAGING_COLLECTION
    )

    verified = store.client.get_collection(
        VERIFIED_COLLECTION
    )

    assert staging.count() == 1776
    assert verified.count() == 0

    model = E5EmbeddingModel(device="cpu")

    classifier = EmotionClassifier()

    details = []

    classifier_correct = 0

    for question, category, language, emotion_id, prefix in CASES:

        vector = model.encode_query(question)

        if hasattr(vector, "tolist"):
            vector = vector.tolist()

        assert len(vector) == 384
        assert all(math.isfinite(x) for x in vector)

        b0, b0_ms = retrieve(
            staging,
            vector,
            category,
            language,
        )

        if emotion_id is not None:

            # The baseline comparison uses the known emotion
            # labels, not predicted labels.

            b1, b1_ms = retrieve(
                staging,
                vector,
                category,
                language,
                emotion_id,
            )

            assert len(b1) == 6

            started = time.perf_counter()

            contextual = filter_contextual_evidence(
                question,
                emotion_id,
                b1,
            )

            b2 = contextual["selected"]

            filter_ms = (
                time.perf_counter() - started
            ) * 1000

            b2_ms = round(b1_ms + filter_ms, 3)

            classification = classifier.classify(
                question
            )

            classifier_correct += int(
                classification["emotion_id"]
                == emotion_id
                and classification["status"]
                == "classified"
            )

            assert len(b2) + len(
                contextual["rejected"]
            ) == len(b1)

            assert [
                row["record_id"] for row in b2
            ] == [
                row["record_id"] for row in b1
                if row in b2
            ]

        else:

            b1 = list(b0)
            b2 = list(b0)

            b1_ms = b0_ms
            b2_ms = b0_ms

            filter_ms = 0.0
            contextual = None
            classification = None

        item = {
            "question": question,
            "category": category,
            "language": language,
            "expected_emotion": emotion_id,
            "expected_topic_prefix": prefix,
            "classification": classification,
            "contextual_filter": contextual,
            "filter_ms": round(filter_ms, 3),
        }

        for name, rows, elapsed in [
            ("B0", b0, b0_ms),
            ("B1", b1, b1_ms),
            ("B2", b2, b2_ms),
        ]:

            item[name] = evaluate_rows(
                rows,
                question,
                emotion_id,
                prefix,
                elapsed,
            )

        details.append(item)

        print("=" * 70)
        print("Question:", question)
        print("Category:", category)
        print("Language:", language)

        for name in ["B0", "B1", "B2"]:

            result = item[name]

            print(
                name,
                "candidates:",
                result["candidate_count"],
            )

            for rank, row in enumerate(
                result["top_three"], 1
            ):

                print(
                    " ", rank,
                    row["record_id"],
                    round(row["score"], 6),
                    row["mapping_id"],
                )

        if contextual is not None:

            print(
                "Detected contexts:",
                contextual["contexts"],
            )

            print(
                "B2 excluded:",
                len(contextual["rejected"]),
            )

    summary = {
        name: metrics(details, name)
        for name in ["B0", "B1", "B2"]
    }

    # Confirm the original baseline alignment results.

    assert summary["B0"]["rank_one_alignment"] == 8
    assert summary["B0"]["emotion_rank_one_alignment"] == 4
    assert summary["B0"]["emotion_top_three_label_hit"] == 7

    assert summary["B1"]["rank_one_alignment"] == 12
    assert summary["B1"]["emotion_rank_one_alignment"] == 8
    assert summary["B1"]["emotion_top_three_label_hit"] == 8

    emotion_details = [
        row for row in details
        if row["category"] == "emotion"
    ]

    b1_count = sum(
        row["B1"]["candidate_count"]
        for row in emotion_details
    )

    b2_count = sum(
        row["B2"]["candidate_count"]
        for row in emotion_details
    )

    for item in details:

        if item["category"] != "emotion":

            assert (
                item["B0"]["top_three"]
                == item["B1"]["top_three"]
                == item["B2"]["top_three"]
            )

    assert (
        summary["B2"]["emotion_policy_top_three_count"]
        == summary["B2"]["emotion_top_three_returned"]
    )

    validate_baselines()

    assert staging.count() == 1776
    assert verified.count() == 0

    report = {
        "evaluation_type": (
            "staging_retrieval_smoke_comparison"
        ),

        "formal_research_evaluation": False,

        "religious_suitability_independently_reviewed": False,

        "production_authorization": False,

        "embedding_model": (
            "intfloat/multilingual-e5-small"
        ),

        "embedding_dimension": 384,

        "policy_version": POLICY_VERSION,

        "staging_records": staging.count(),

        "verified_records": verified.count(),

        "baseline_sha256": {
            path.name: fingerprint(path)
            for path in BASELINES
        },

        "classifier_smoke_test": {
            "correct": classifier_correct,
            "total": 8,
            "independent_test_set": False,
            "used_for_retrieval_comparison": False,
        },

        "candidate_retention": {
            "B1": b1_count,
            "B2": b2_count,
            "excluded": b1_count - b2_count,
            "reduction_percent": round(
                100 * (b1_count - b2_count)
                / b1_count,
                2,
            ),
        },

        "metrics": summary,

        "details": details,
    }

    with output_path.open(
        "x", encoding="utf-8"
    ) as handle:

        json.dump(
            report,
            handle,
            ensure_ascii=False,
            indent=2,
        )

    print("\n===== COMPARISON SUMMARY =====")

    for name, values in summary.items():

        print(name)

        for key, value in values.items():
            print(" ", key, ":", value)

    print(
        "\nClassifier smoke test:",
        f"{classifier_correct}/8",
    )

    print("B1 emotion candidates:", b1_count)
    print("B2 emotion candidates:", b2_count)
    print("Excluded candidates:", b1_count - b2_count)

    print("Staging records:", staging.count())
    print("Verified records:", verified.count())
    print("Result file:", output_path)

    print("B0 AND B1 BASELINES PRESERVED")
    print("COMPARISON COMPLETED")
    print("NO LLM CALLS")
    print("NO DATASET RECORDS MODIFIED")


if __name__ == "__main__":
    main()
