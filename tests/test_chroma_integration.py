import numpy as np
import pytest

from ai_engine.chroma_store import STAGING_COLLECTION, VERIFIED_COLLECTION
from ai_engine.ingest_mysql import (
    build_chroma_records,
    index_records,
    is_approved_and_verified,
)


def sample_verse(**overrides):
    row = {
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "arabic_text": "عَمَّ يَتَسَاءَلُونَ",
        "arabic_source_id": "SRC-AR",
        "text_edition": "edition-1",
        "text_version": "1.0",
        "arabic_text_sha256": "a" * 64,
        "content_review_status": "pending",
        "verified": 0,
        "source_verified": 1,
        "scope": "Juz 30",
        "source_title": "Arabic source",
        "source_publisher": "Publisher",
        "source_url": "https://example.org/arabic",
        "source_attribution": "Attribution text",
    }
    row.update(overrides)
    return row


def sample_translation(language="ms", **overrides):
    row = {
        "translation_id": 1 if language == "ms" else 2,
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "language_code": language,
        "translation_text": "Sample translation text",
        "footnotes": None,
        "quranenc_record_id": "QENC-1",
        "translator": "Translator",
        "source_id": f"SRC-{language.upper()}",
        "translation_version": "1.0",
        "content_review_status": "pending",
        "verified": 0,
        "source_verified": 1,
        "parent_verse_verified": 0,
        "parent_verse_status": "pending",
        "parent_source_verified": 1,
        "scope": "Juz 30",
        "source_title": "Translation source",
        "source_publisher": "Publisher",
        "source_url": "https://example.org/translation",
        "source_attribution": "Attribution text",
    }
    row.update(overrides)
    return row


def test_builds_one_arabic_and_two_translation_documents():
    records = build_chroma_records(
        [sample_verse()],
        [sample_translation("ms"), sample_translation("en")],
    )
    assert len(records) == 3
    assert [r["metadata"]["language_code"] for r in records] == ["ar", "ms", "en"]


def test_deterministic_ids_are_created():
    first = build_chroma_records([sample_verse()], [sample_translation("ms")])
    second = build_chroma_records([sample_verse()], [sample_translation("ms")])
    assert [r["id"] for r in first] == [r["id"] for r in second]


def test_pending_records_are_not_eligible_for_verified_collection():
    records = build_chroma_records(
        [sample_verse()],
        [sample_translation("ms"), sample_translation("en")],
    )
    assert not any(record["verified_eligible"] for record in records)


def test_only_verified_and_approved_records_are_eligible():
    assert is_approved_and_verified({
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
    })

    assert not is_approved_and_verified({
        "verified": True,
        "source_verified": True,
        "content_review_status": "verified",
    })

    assert not is_approved_and_verified({
        "verified": 0,
        "source_verified": 1,
        "content_review_status": "approved",
    })

    assert not is_approved_and_verified({
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "pending",
    })

    assert not is_approved_and_verified({
        "verified": 1,
        "source_verified": 0,
        "content_review_status": "approved",
    })

    assert not is_approved_and_verified({
        "verified": 1,
        "content_review_status": "approved",
    })


def test_footnotes_null_and_empty_are_distinguished():
    null_record = build_chroma_records(
        [], [sample_translation("ms", footnotes=None)]
    )[0]
    empty_record = build_chroma_records(
        [], [sample_translation("ms", footnotes="")]
    )[0]
    assert null_record["metadata"]["footnotes_is_null"] is True
    assert "footnotes" not in null_record["metadata"]
    assert empty_record["metadata"]["footnotes_is_null"] is False
    assert empty_record["metadata"]["footnotes"] == ""


def test_rejects_unsupported_translation_language():
    with pytest.raises(ValueError, match="Unsupported translation language"):
        build_chroma_records([], [sample_translation("fr")])


def test_rejects_duplicate_deterministic_ids():
    with pytest.raises(ValueError, match="Duplicate deterministic"):
        build_chroma_records(
            [sample_verse(), sample_verse()],
            [],
        )


class FakeStore:
    def __init__(self):
        self.upserts = []
        self.prunes = []

    def upsert_documents(self, collection_name, ids, documents, metadatas, embeddings):
        self.upserts.append((collection_name, list(ids), len(embeddings)))

    def prune_stale_ids(self, collection_name, keep_ids, *, record_types):
        assert record_types == {"arabic_verse", "translation"}
        self.prunes.append((collection_name, set(keep_ids)))
        return 0


class FakeEmbeddingModel:
    def encode_documents(self, documents, batch_size=16):
        return np.ones((len(documents), 384), dtype=np.float32)


def test_index_records_writes_staging_and_empty_verified_snapshot():
    records = build_chroma_records(
        [sample_verse()],
        [sample_translation("ms"), sample_translation("en")],
    )
    store = FakeStore()
    result = index_records(records, store, FakeEmbeddingModel())

    assert result["staging_upserted"] == 3
    assert result["verified_upserted"] == 0
    assert store.upserts[0][0] == STAGING_COLLECTION
    assert len(store.upserts) == 1
    # Verified collection is reconciled even when the approved set is empty.
    assert store.prunes == [(VERIFIED_COLLECTION, set())]


def test_index_records_sends_approved_records_to_verified_collection():
    verse = sample_verse(
        content_review_status="approved",
        verified=1,
    )
    records = build_chroma_records([verse], [])
    store = FakeStore()
    result = index_records(records, store, FakeEmbeddingModel())

    assert result["verified_upserted"] == 1
    assert any(call[0] == VERIFIED_COLLECTION for call in store.upserts)
