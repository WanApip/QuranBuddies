"""Ingest reviewed MySQL knowledge_records into Daniel's ChromaDB collections.

Usage from the QuranBuddies project root:
    python -m ai_engine.ingest_knowledge_mysql --dry-run
    python -m ai_engine.ingest_knowledge_mysql --apply

The staging collection receives all structurally valid records. The verified
collection receives only records whose content, review status, and source are
all approved/verified. This script prunes only records marked
record_type=knowledge_record, never Quran verse/translation documents.
"""
from __future__ import annotations

import argparse
import json
from typing import Any

from .chroma_store import ChromaStore, STAGING_COLLECTION, VERIFIED_COLLECTION
from .evidence_formatter import valid_verse_id

from .emotion_metadata import (
    fetch_emotion_metadata,
    normalize_emotion_id,
)


APPROVED_STATUS = "approved"
ALLOWED_CATEGORIES = {"tajweed", "story", "emotion"}
ALLOWED_LANGUAGES = {"en", "ms"}


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def fetch_mysql_snapshot(connection):
    """Read knowledge records, source provenance and linked verse IDs."""
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                kr.record_id, kr.category, kr.snippet, kr.language_code,
                kr.source_id, kr.content_review_status, kr.verified,
                s.title AS source_title,
                s.publisher AS source_publisher,
                s.source_url AS source_url,
                s.attribution AS source_attribution,
                s.verified AS source_verified,
                (
                    SELECT COUNT(*)
                    FROM dataset_record_provenance AS p
                    WHERE p.entity_id = kr.record_id
                      AND p.entity_type = 'knowledge_record'
                ) AS provenance_count,
                (
                    SELECT COUNT(*)
                    FROM dataset_record_provenance AS p
                    WHERE p.entity_id = kr.record_id
                      AND p.entity_type = 'knowledge_record'
                      AND p.approved_for_rag = 1
                ) AS approved_provenance_count
            FROM knowledge_records AS kr
            INNER JOIN sources AS s
                ON s.source_id = kr.source_id
            ORDER BY kr.record_id
            """
        )
        records = cursor.fetchall()

        cursor.execute(
            """
            SELECT record_id, verse_id
            FROM knowledge_record_verses
            ORDER BY record_id, verse_id
            """
        )
        relationships = cursor.fetchall()

        emotion_metadata = fetch_emotion_metadata(connection)

        for row in records:
            if row.get("category") == "emotion":
                record_id = row["record_id"]

                if record_id not in emotion_metadata:
                    raise ValueError(
                        f"Missing emotion metadata: {record_id}"
                    )

                row.update(emotion_metadata[record_id])

        return records, relationships
    finally:
        cursor.close()


def build_knowledge_chroma_records(
    rows: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate MySQL rows and create deterministic Chroma documents."""
    verse_map: dict[str, list[str]] = {}
    known_ids = {str(row["record_id"]) for row in rows}

    for relation in relationships:
        record_id = str(relation["record_id"])
        verse_id = str(relation["verse_id"])
        if record_id not in known_ids:
            raise ValueError(
                f"Knowledge verse relationship references unknown record {record_id!r}."
            )
        if not valid_verse_id(verse_id):
            raise ValueError(
                f"Knowledge record {record_id!r} references invalid/out-of-scope verse {verse_id!r}."
            )
        verse_map.setdefault(record_id, []).append(verse_id)

    records = []
    for row in rows:
        record_id = str(row.get("record_id") or "").strip()
        category = str(row.get("category") or "").strip().lower()
        language = str(row.get("language_code") or "").strip().lower()
        snippet = row.get("snippet")
        source_id = str(row.get("source_id") or "").strip()
        status = str(row.get("content_review_status") or "pending").strip().lower()
        verified = _as_bool(row.get("verified"))
        source_verified = _as_bool(row.get("source_verified"))

        if not record_id or not source_id:
            raise ValueError("Knowledge record_id and source_id are required.")
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(
                f"Unsupported category {category!r} for knowledge record {record_id!r}."
            )
        if language not in ALLOWED_LANGUAGES:
            raise ValueError(
                f"Unsupported language {language!r} for knowledge record {record_id!r}."
            )
        if not isinstance(snippet, str) or not snippet.strip():
            raise ValueError(
                f"Knowledge snippet is empty for record {record_id!r}."
            )

        verse_ids = sorted(set(verse_map.get(record_id, [])))
        provenance_count = int(
            row.get("provenance_count") or 0
        )

        approved_provenance_count = int(
            row.get("approved_provenance_count") or 0
        )

        approved_for_rag = (
            provenance_count == 1
            and approved_provenance_count == 1
        )

        eligible = (
            verified
            and status == APPROVED_STATUS
            and source_verified
            and approved_for_rag
        )

        metadata = {
            "record_id": record_id,
            "record_type": "knowledge_record",
            "category": category,
            "language_code": language,
            "source_id": source_id,
            "verified": verified,
            "source_verified": source_verified,
            "approved_for_rag": approved_for_rag,
            "provenance_count": provenance_count,
            "content_review_status": status,
            "verse_ids_json": json.dumps(verse_ids, ensure_ascii=False),
            "source_title": row.get("source_title") or "",
            "source_publisher": row.get("source_publisher") or "",
            "source_url": row.get("source_url") or "",
            "source_attribution": row.get("source_attribution") or "",
        }

        if metadata["category"] == "emotion":
            emotion_id = normalize_emotion_id(
                row.get("emotion_id")
            )

            mapping_id = row.get("mapping_id")

            if not isinstance(mapping_id, str) or not mapping_id.strip():
                raise ValueError(
                    "Missing authoritative emotion mapping ID."
                )

            metadata["emotion_id"] = emotion_id
            metadata["mapping_id"] = mapping_id

        records.append({
            "id": f"knowledge:{record_id}",
            "document": snippet,
            "metadata": metadata,
            "verified_eligible": eligible,
        })

    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate Chroma IDs generated for knowledge records.")
    return records


def _prune_knowledge_ids(store, collection_name: str, keep_ids: set[str]) -> int:
    """Prune only knowledge-record documents, preserving Quran documents."""
    collection = store.get_collection(collection_name)
    existing = collection.get(
        where={"record_type": "knowledge_record"},
        include=["metadatas"],
    )
    existing_ids = existing.get("ids") or []
    stale = [item for item in existing_ids if item not in keep_ids]
    for start in range(0, len(stale), 500):
        collection.delete(ids=stale[start:start + 500])
    return len(stale)


def index_knowledge_records(
    records: list[dict[str, Any]],
    store,
    embedding_model,
    *,
    prune_staging: bool = False,
) -> dict[str, int]:
    """Upsert all records to staging and eligible records to verified."""
    all_ids = [record["id"] for record in records]
    verified_records = [
        record for record in records if record["verified_eligible"]
    ]
    verified_ids = [record["id"] for record in verified_records]

    if records:
        documents = [record["document"] for record in records]
        embeddings = embedding_model.encode_documents(
            documents,
            batch_size=16,
        )
        if len(embeddings) != len(records):
            raise ValueError("Embedding model returned an unexpected vector count.")

        store.upsert_documents(
            STAGING_COLLECTION,
            all_ids,
            documents,
            [record["metadata"] for record in records],
            embeddings,
        )

        if verified_records:
            indices = [
                index for index, record in enumerate(records)
                if record["verified_eligible"]
            ]
            store.upsert_documents(
                VERIFIED_COLLECTION,
                verified_ids,
                [documents[index] for index in indices],
                [records[index]["metadata"] for index in indices],
                embeddings[indices],
            )

    # Always reconcile the verified knowledge subset. Quran records in the
    # same collection are untouched because pruning is scoped by record_type.
    verified_deleted = _prune_knowledge_ids(
        store, VERIFIED_COLLECTION, set(verified_ids)
    )

    staging_deleted = 0
    if prune_staging:
        staging_deleted = _prune_knowledge_ids(
            store, STAGING_COLLECTION, set(all_ids)
        )

    return {
        "staging_upserted": len(records),
        "verified_upserted": len(verified_records),
        "verified_stale_deleted": verified_deleted,
        "staging_stale_deleted": staging_deleted,
    }


def _load_database_connection():
    from backend.db import get_db_connection
    return get_db_connection()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Index reviewed QuranBuddies knowledge records in ChromaDB."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--prune-staging",
        action="store_true",
        help="Also remove stale knowledge records from staging; does not touch Quran documents.",
    )
    args = parser.parse_args(argv)

    connection = _load_database_connection()
    try:
        rows, relationships = fetch_mysql_snapshot(connection)
    finally:
        connection.close()

    records = build_knowledge_chroma_records(rows, relationships)
    eligible = sum(1 for record in records if record["verified_eligible"])

    print("=" * 64)
    print("QURANBUDDIES – MYSQL KNOWLEDGE TO CHROMADB")
    print("=" * 64)
    print(f"MySQL knowledge records: {len(rows)}")
    print(f"Knowledge-to-verse relationships: {len(relationships)}")
    print(f"Validated Chroma documents: {len(records)}")
    print(f"Eligible verified documents: {eligible}")
    print(f"Pending/unapproved documents: {len(records) - eligible}")

    if not args.apply:
        print("\\nDRY RUN ONLY – no embeddings or ChromaDB writes were performed.")
        print("To apply: python -m ai_engine.ingest_knowledge_mysql --apply")
        return 0

    store = ChromaStore()
    if records:
        from .embeddings import E5EmbeddingModel
        print("\\nLoading Afif's E5 embedding model on CPU...")
        embedding_model = E5EmbeddingModel(device="cpu")
    else:
        embedding_model = None
        print("\\nNo knowledge records found; no embedding model will be loaded.")

    result = index_knowledge_records(
        records,
        store,
        embedding_model,
        prune_staging=args.prune_staging,
    )
    print("\\nKnowledge ingestion committed:")
    print(f"  staging upserted:        {result['staging_upserted']}")
    print(f"  verified upserted:       {result['verified_upserted']}")
    print(f"  verified stale deleted:  {result['verified_stale_deleted']}")
    print(f"  staging stale deleted:   {result['staging_stale_deleted']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
