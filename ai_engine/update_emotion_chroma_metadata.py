"""Update emotion metadata without regenerating embeddings."""

import argparse
from collections import Counter

import numpy as np

from backend.db import get_db_connection

from .chroma_store import (
    ChromaStore,
    STAGING_COLLECTION,
    VERIFIED_COLLECTION,
)

from .ingest_knowledge_mysql import (
    fetch_mysql_snapshot,
    build_knowledge_chroma_records,
)


NEW_FIELDS = {
    "emotion_id",
    "mapping_id",
}


def snapshot(collection):

    result = collection.get(
        include=[
            "documents",
            "metadatas",
            "embeddings",
        ]
    )

    return {
        record_id: {
            "document": document,
            "metadata": metadata,
            "embedding": np.asarray(
                embedding,
                dtype=np.float32,
            ),
        }
        for record_id, document, metadata, embedding
        in zip(
            result["ids"],
            result["documents"],
            result["metadatas"],
            result["embeddings"],
        )
    }


def main():

    parser = argparse.ArgumentParser(
        description="Emotion metadata migration"
    )

    modes = parser.add_mutually_exclusive_group()

    modes.add_argument(
        "--dry-run",
        action="store_true",
    )

    modes.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    print("=" * 64)
    print("QURANBUDDIES - EMOTION METADATA MIGRATION")
    print("=" * 64)

    connection = get_db_connection()

    try:
        rows, relationships = fetch_mysql_snapshot(
            connection
        )
    finally:
        connection.close()

    records = build_knowledge_chroma_records(
        rows,
        relationships,
    )

    assert len(records) == 84

    assert not any(
        record["verified_eligible"]
        for record in records
    )

    expected = {
        record["id"]: record
        for record in records
        if record["metadata"]["category"] == "emotion"
    }

    assert len(expected) == 48

    store = ChromaStore()

    staging = store.client.get_collection(
        STAGING_COLLECTION
    )

    verified = store.client.get_collection(
        VERIFIED_COLLECTION
    )

    assert staging.count() == 1776
    assert verified.count() == 0

    before = snapshot(staging)

    assert len(before) == 1776

    actual_emotion_ids = {
        record_id
        for record_id, item in before.items()
        if item["metadata"].get("category") == "emotion"
        and item["metadata"].get("record_type")
        == "knowledge_record"
    }

    assert actual_emotion_ids == set(expected)

    update_ids = []
    update_metadata = []
    already_current = 0

    for record_id, record in sorted(
        expected.items()
    ):

        existing = before[record_id]

        old_metadata = existing["metadata"]
        new_metadata = record["metadata"]

        assert (
            existing["document"]
            == record["document"]
        ), f"Document mismatch: {record_id}"

        old_base = {
            key: value
            for key, value in old_metadata.items()
            if key not in NEW_FIELDS
        }

        new_base = {
            key: value
            for key, value in new_metadata.items()
            if key not in NEW_FIELDS
        }

        assert old_base == new_base, (
            f"Unexpected metadata mismatch: {record_id}"
        )

        assert new_metadata["verified"] is False
        assert new_metadata["source_verified"] is False
        assert new_metadata["approved_for_rag"] is False

        if old_metadata == new_metadata:

            already_current += 1
            continue

        update_ids.append(record_id)

        update_metadata.append({
            "emotion_id": new_metadata["emotion_id"],
            "mapping_id": new_metadata["mapping_id"],
        })

    print("Staging records:", staging.count())
    print("Verified records:", verified.count())
    print("Emotion records validated:", len(expected))
    print("Metadata updates required:", len(update_ids))
    print("Already current:", already_current)

    if not args.apply:

        print("\nDRY RUN PASSED")
        print("NO DATASET OR VECTOR MODIFICATIONS")
        return

    if update_ids:

        staging.update(
            ids=update_ids,
            metadatas=update_metadata,
        )

    print("\nMetadata records updated:", len(update_ids))

    after = snapshot(staging)

    assert set(before) == set(after)

    documents_checked = 0
    embeddings_checked = 0
    unchanged_metadata = 0

    for record_id, old in before.items():

        new = after[record_id]

        assert old["document"] == new["document"], (
            f"Document changed: {record_id}"
        )

        documents_checked += 1

        assert old["embedding"].shape == (384,)
        assert new["embedding"].shape == (384,)

        assert np.array_equal(
            old["embedding"],
            new["embedding"],
        ), f"Embedding changed: {record_id}"

        embeddings_checked += 1

        if record_id in expected:

            assert (
                new["metadata"]
                == expected[record_id]["metadata"]
            ), f"Emotion metadata mismatch: {record_id}"

        else:

            assert (
                old["metadata"]
                == new["metadata"]
            ), f"Unrelated metadata changed: {record_id}"

            unchanged_metadata += 1

    coverage = Counter(
        (
            after[record_id]["metadata"]["emotion_id"],
            after[record_id]["metadata"]["language_code"],
        )
        for record_id in expected
    )

    required_coverage = {
        (emotion, language): 6
        for emotion in [
            "fear",
            "happiness",
            "sadness",
            "worry",
        ]
        for language in ["en", "ms"]
    }

    assert dict(coverage) == required_coverage

    assert documents_checked == 1776
    assert embeddings_checked == 1776
    assert unchanged_metadata == 1728

    assert staging.count() == 1776
    assert verified.count() == 0

    print("\n===== EMOTION COVERAGE =====")

    for key, count in sorted(
        coverage.items()
    ):
        print(key, ":", count)

    print("\n===== MIGRATION VALIDATION =====")

    print("Documents preserved:", documents_checked)
    print("Embeddings preserved:", embeddings_checked)
    print("Unrelated metadata preserved:", unchanged_metadata)
    print("Emotion metadata validated:", len(expected))
    print("Staging records:", staging.count())
    print("Verified records:", verified.count())

    print("\nALL EMOTION METADATA MIGRATION CHECKS PASSED")
    print("NO EMBEDDINGS REGENERATED")
    print("NO MYSQL DATA MODIFIED")
    print("NO APPROVAL FLAGS CHANGED")


if __name__ == "__main__":
    main()
