"""Ingest Juz 30 Quran text from MySQL into persistent ChromaDB.

Run from the project root:
    python -m ai_engine.ingest_mysql --dry-run
    python -m ai_engine.ingest_mysql --apply

MySQL remains the source of truth. ChromaDB is a rebuildable search index.
"""

from __future__ import annotations

import argparse
from typing import Any

from .chroma_store import (
    ChromaStore,
    STAGING_COLLECTION,
    VERIFIED_COLLECTION,
)


APPROVED_REVIEW_STATUSES = {"approved"}


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def is_approved_and_verified(record: dict[str, Any]) -> bool:
    """Strict eligibility rule for the production verified collection."""
    return (
        _as_bool(record.get("verified"))
        and _as_bool(record.get("source_verified"))
        and str(record.get("content_review_status") or "").strip().lower()
        in APPROVED_REVIEW_STATUSES
    )


def _clean_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Chroma metadata accepts scalar values, not None or nested objects."""
    cleaned = {}
    for key, value in metadata.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            cleaned[key] = value
        else:
            cleaned[key] = str(value)
    return cleaned


def _source_metadata(row: dict[str, Any]) -> dict[str, Any]:
    # source_id is assigned explicitly by the verse/translation mapper because
    # the Arabic verse table uses arabic_source_id while translations use source_id.
    return {
        "source_title": row.get("source_title"),
        "source_publisher": row.get("source_publisher"),
        "source_url": row.get("source_url"),
        "source_attribution": row.get("source_attribution"),
    }


def build_chroma_records(
    verses: list[dict[str, Any]],
    translations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert MySQL rows into deterministic Chroma documents and metadata."""
    records: list[dict[str, Any]] = []

    for row in verses:
        verse_id = str(row["verse_id"])
        text = row.get("arabic_text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Arabic text is empty for verse {verse_id}.")

        status = row.get("content_review_status") or "pending"
        record_id = f"verse:{verse_id}:ar"
        metadata = {
            "record_id": record_id,
            "record_type": "arabic_verse",
            "category": "quran_verse",
            "verse_id": verse_id,
            "surah_no": int(row["surah_no"]),
            "ayah_no": int(row["ayah_no"]),
            "language_code": "ar",
            "language": "ar",
            "source_id": row.get("arabic_source_id"),
            "verified": _as_bool(row.get("verified")),
            "content_review_status": str(status),
            "scope": row.get("scope") or "Juz 30",
            "text_edition": row.get("text_edition"),
            "text_version": row.get("text_version"),
            "arabic_text_sha256": row.get("arabic_text_sha256"),
            **_source_metadata(row),
        }
        records.append({
            "id": record_id,
            "document": text,
            "metadata": _clean_metadata(metadata),
            "verified_eligible": is_approved_and_verified({
                "verified": row.get("verified"),
                "content_review_status": status,
                "source_verified": row.get("source_verified"),
            }),
        })

    for row in translations:
        verse_id = str(row["verse_id"])
        language_code = str(row["language_code"]).lower()
        if language_code not in {"en", "ms"}:
            raise ValueError(
                f"Unsupported translation language {language_code!r} for verse {verse_id}."
            )
        text = row.get("translation_text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Translation text is empty for verse {verse_id} ({language_code})."
            )

        source_id = str(row["source_id"])
        version = str(row.get("translation_version") or "")
        record_id = (
            f"translation:{verse_id}:{language_code}:{source_id}:"
            f"{version or 'default'}:{int(row['translation_id'])}"
        )
        status = row.get("content_review_status") or "pending"
        footnotes = row.get("footnotes")

        metadata = {
            "record_id": record_id,
            "record_type": "translation",
            "category": "quran_translation",
            "translation_id": int(row["translation_id"]),
            "verse_id": verse_id,
            "surah_no": int(row["surah_no"]),
            "ayah_no": int(row["ayah_no"]),
            "language_code": language_code,
            "language": language_code,
            "source_id": source_id,
            "verified": _as_bool(row.get("verified")),
            "content_review_status": str(status),
            "scope": row.get("scope") or "Juz 30",
            "translator": row.get("translator"),
            "quranenc_record_id": row.get("quranenc_record_id"),
            "translation_version": row.get("translation_version"),
            # Preserve the distinction between SQL NULL and an empty footnote.
            "footnotes_is_null": footnotes is None,
            **_source_metadata(row),
        }
        if footnotes is not None:
            metadata["footnotes"] = footnotes

        records.append({
            "id": record_id,
            "document": text,
            "metadata": _clean_metadata(metadata),
            "verified_eligible": (
                is_approved_and_verified({
                    "verified": row.get("verified"),
                    "content_review_status": status,
                    "source_verified": row.get("source_verified"),
                })
                and is_approved_and_verified({
                    "verified": row.get("parent_verse_verified"),
                    "content_review_status": row.get("parent_verse_status"),
                    "source_verified": row.get("parent_source_verified"),
                })
            ),
        })

    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate deterministic Chroma record IDs were generated.")
    return records


def fetch_mysql_snapshot(connection):
    """Fetch the current Juz 30 rows using the existing database schema."""
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                v.verse_id, v.surah_no, v.ayah_no, v.arabic_text,
                v.arabic_source_id, v.text_edition, v.text_version,
                v.arabic_text_sha256, v.content_review_status, v.verified,
                v.scope,
                s.title AS source_title,
                s.publisher AS source_publisher,
                s.source_url AS source_url,
                s.attribution AS source_attribution,
                s.verified AS source_verified
            FROM verses AS v
            LEFT JOIN sources AS s
                ON s.source_id = v.arabic_source_id
            WHERE v.scope = %s
            ORDER BY v.surah_no, v.ayah_no
            """,
            ("Juz 30",),
        )
        verses = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                t.translation_id, t.verse_id, v.surah_no, v.ayah_no,
                t.language_code, t.translation_text, t.footnotes,
                t.quranenc_record_id, t.translator, t.source_id,
                t.translation_version, t.content_review_status, t.verified,
                v.verified AS parent_verse_verified,
                v.content_review_status AS parent_verse_status,
                vs.verified AS parent_source_verified,
                v.scope,
                s.title AS source_title,
                s.publisher AS source_publisher,
                s.source_url AS source_url,
                s.attribution AS source_attribution,
                s.verified AS source_verified
            FROM translations AS t
            INNER JOIN verses AS v
                ON v.verse_id = t.verse_id
            LEFT JOIN sources AS s
                ON s.source_id = t.source_id
            LEFT JOIN sources AS vs
                ON vs.source_id = v.arabic_source_id
            WHERE v.scope = %s
            ORDER BY v.surah_no, v.ayah_no, t.language_code
            """,
            ("Juz 30",),
        )
        translations = cursor.fetchall()
        return verses, translations
    finally:
        cursor.close()


def index_records(
    records: list[dict[str, Any]],
    store,
    embedding_model,
    prune_staging: bool = False,
) -> dict[str, int]:
    """Embed once, upsert staging and approved records, then reconcile verified IDs."""
    if not records:
        raise ValueError("No Juz 30 records were found in MySQL.")

    ids = [record["id"] for record in records]
    documents = [record["document"] for record in records]
    metadatas = [record["metadata"] for record in records]

    embeddings = embedding_model.encode_documents(documents, batch_size=16)
    if len(embeddings) != len(records):
        raise ValueError("Embedding model returned an unexpected number of vectors.")

    store.upsert_documents(
        STAGING_COLLECTION, ids, documents, metadatas, embeddings
    )

    verified_indices = [
        index for index, record in enumerate(records)
        if record["verified_eligible"]
    ]
    verified_ids = [ids[index] for index in verified_indices]
    if verified_indices:
        verified_embeddings = embeddings[verified_indices]
        store.upsert_documents(
            VERIFIED_COLLECTION,
            verified_ids,
            [documents[index] for index in verified_indices],
            [metadatas[index] for index in verified_indices],
            verified_embeddings,
        )

    # Always reconcile the verified collection so revoked/pending records
    # cannot remain searchable as approved content.
    verified_deleted = store.prune_stale_ids(
        VERIFIED_COLLECTION,
        set(verified_ids),
        record_types={"arabic_verse", "translation"},
    )

    staging_deleted = 0
    if prune_staging:
        staging_deleted = store.prune_stale_ids(
            STAGING_COLLECTION,
            set(ids),
            record_types={"arabic_verse", "translation"},
        )

    return {
        "staging_upserted": len(records),
        "verified_upserted": len(verified_indices),
        "verified_stale_deleted": verified_deleted,
        "staging_stale_deleted": staging_deleted,
    }


def _load_database_connection():
    try:
        from backend.db import get_db_connection
    except ImportError as exc:
        raise RuntimeError(
            "Could not import backend.db. Run this command from the QuranBuddies project root."
        ) from exc
    return get_db_connection()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Index QuranBuddies Juz 30 MySQL content in ChromaDB."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Read and validate MySQL rows without embedding or writing ChromaDB.",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Generate embeddings and write the ChromaDB collections.",
    )
    parser.add_argument(
        "--prune-stale",
        action="store_true",
        help="Also remove staging records no longer present in the MySQL snapshot.",
    )
    args = parser.parse_args(argv)

    connection = _load_database_connection()
    try:
        verses, translations = fetch_mysql_snapshot(connection)
    finally:
        connection.close()

    records = build_chroma_records(verses, translations)
    verified_count = sum(1 for record in records if record["verified_eligible"])
    print("=" * 64)
    print("QURANBUDDIES – MYSQL TO CHROMADB INGESTION")
    print("=" * 64)
    print(f"MySQL Juz 30 Arabic verses: {len(verses)}")
    print(f"MySQL Juz 30 translations: {len(translations)}")
    print(f"Total Chroma documents: {len(records)}")
    print(f"Eligible verified documents: {verified_count}")
    print(f"Pending/unapproved documents: {len(records) - verified_count}")

    if not args.apply:
        print("\nDRY RUN ONLY – no embeddings or ChromaDB writes were performed.")
        print("To apply: python -m ai_engine.ingest_mysql --apply")
        return 0

    from .embeddings import E5EmbeddingModel

    print("\nLoading Afif's E5 embedding model on CPU...")
    embedding_model = E5EmbeddingModel(device="cpu")
    store = ChromaStore()
    result = index_records(
        records,
        store,
        embedding_model,
        prune_staging=args.prune_stale,
    )

    print("\nChromaDB ingestion committed:")
    print(f"  staging upserted:        {result['staging_upserted']}")
    print(f"  verified upserted:       {result['verified_upserted']}")
    print(f"  verified stale deleted:  {result['verified_stale_deleted']}")
    print(f"  staging stale deleted:   {result['staging_stale_deleted']}")
    print(f"  staging collection:     {store.count(STAGING_COLLECTION)}")
    print(f"  verified collection:    {store.count(VERIFIED_COLLECTION)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
