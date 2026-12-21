"""Authoritative emotion metadata for QuranBuddies."""

from __future__ import annotations

import json
from collections import Counter


SUPPORTED_EMOTIONS = frozenset({
    "fear",
    "happiness",
    "sadness",
    "worry",
})

SUPPORTED_LANGUAGES = frozenset({
    "en",
    "ms",
})


def normalize_emotion_id(value):
    if not isinstance(value, str):
        raise ValueError(
            "Emotion ID must be a string."
        )

    value = value.strip().lower()

    if value not in SUPPORTED_EMOTIONS:
        raise ValueError(
            f"Unsupported emotion ID: {value!r}"
        )

    return value


def fetch_emotion_metadata(connection):
    """Read and validate authoritative emotion mappings."""

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                k.record_id,
                k.language_code,
                k.snippet,
                k.source_id,
                p.original_record_json
            FROM knowledge_records k
            LEFT JOIN dataset_record_provenance p
                ON p.entity_id = k.record_id
                AND p.entity_type = 'knowledge_record'
            WHERE k.category = 'emotion'
            ORDER BY k.record_id
        """)

        records = cursor.fetchall()

        cursor.execute("""
            SELECT
                mapping_id,
                emotion_id,
                reference_range
            FROM emotion_mapping_groups
        """)

        groups = {
            row["mapping_id"]: row
            for row in cursor.fetchall()
        }

        cursor.execute("""
            SELECT
                mapping_id,
                verse_id
            FROM emotion_mapping_group_verses
        """)

        group_verses = {}

        for row in cursor.fetchall():
            group_verses.setdefault(
                row["mapping_id"], set()
            ).add(row["verse_id"])

        cursor.execute("""
            SELECT
                r.record_id,
                r.verse_id
            FROM knowledge_record_verses r
            JOIN knowledge_records k
                ON k.record_id = r.record_id
            WHERE k.category = 'emotion'
        """)

        knowledge_verses = {}

        for row in cursor.fetchall():
            knowledge_verses.setdefault(
                row["record_id"], set()
            ).add(row["verse_id"])

    finally:
        cursor.close()

    result = {}

    for row in records:

        record_id = row["record_id"]

        if record_id in result:
            raise ValueError(
                f"Ambiguous provenance: {record_id}"
            )

        original = row["original_record_json"]

        if isinstance(original, (str, bytes)):
            original = json.loads(original)

        if not isinstance(original, dict):
            raise ValueError(
                f"Missing provenance: {record_id}"
            )

        if original.get("record_id") != record_id:
            raise ValueError(
                f"Record ID mismatch: {record_id}"
            )

        if original.get("category") != "emotion":
            raise ValueError(
                f"Category mismatch: {record_id}"
            )

        language = row["language_code"]

        if (
            language not in SUPPORTED_LANGUAGES
            or original.get("language") != language
        ):
            raise ValueError(
                f"Language mismatch: {record_id}"
            )

        if original.get("snippet") != row["snippet"]:
            raise ValueError(
                f"Snippet mismatch: {record_id}"
            )

        if original.get("source_id") != row["source_id"]:
            raise ValueError(
                f"Source mismatch: {record_id}"
            )

        emotion_id = normalize_emotion_id(
            original.get("emotion_id")
        )

        mapping_id = original.get("mapping_id")

        if mapping_id not in groups:
            raise ValueError(
                f"Missing mapping group: {record_id}"
            )

        group = groups[mapping_id]

        if group["emotion_id"] != emotion_id:
            raise ValueError(
                f"Emotion mismatch: {record_id}"
            )

        if (
            group["reference_range"]
            != original.get("reference_range")
        ):
            raise ValueError(
                f"Reference range mismatch: {record_id}"
            )

        verses = set(
            original.get("verse_ids") or []
        )

        if not verses:
            raise ValueError(
                f"Missing verse references: {record_id}"
            )

        if (
            verses != group_verses.get(mapping_id)
            or verses != knowledge_verses.get(record_id)
        ):
            raise ValueError(
                f"Verse relationship mismatch: {record_id}"
            )

        result[record_id] = {
            "emotion_id": emotion_id,
            "mapping_id": mapping_id,
        }

    return result


def validate_current_dataset(metadata):
    """Validate the current Phase 5 dataset distribution."""

    if len(metadata) != 48:
        raise ValueError(
            "Expected 48 emotion knowledge records."
        )

    distribution = Counter(
        item["emotion_id"]
        for item in metadata.values()
    )

    expected = {
        emotion_id: 12
        for emotion_id in SUPPORTED_EMOTIONS
    }

    if dict(distribution) != expected:
        raise ValueError(
            f"Unexpected distribution: {distribution}"
        )

    groups = Counter(
        item["mapping_id"]
        for item in metadata.values()
    )

    if len(groups) != 24:
        raise ValueError(
            "Expected 24 emotion mapping groups."
        )

    if any(count != 2 for count in groups.values()):
        raise ValueError(
            "Each mapping group must have two records."
        )

    return dict(distribution)
