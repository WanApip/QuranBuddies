import json

import numpy as np
import pytest

from ai_engine.chroma_knowledge_retriever import ChromaKnowledgeRetriever
from ai_engine.ingest_knowledge_mysql import (
    build_knowledge_chroma_records,
    index_knowledge_records,
)
from ai_engine.mysql_verse_service import MySQLVerseService
from ai_engine.production_rag import ProductionRAG


def knowledge_row(**overrides):
    row = {
        "record_id": "KR-001",
        "category": "tajweed",
        "snippet": "Reviewed Tajweed explanation.",
        "language_code": "en",
        "source_id": "SRC-001",
        "content_review_status": "approved",
        "verified": 1,
        "source_verified": 1,
        "provenance_count": 1,
        "approved_provenance_count": 1,
        "source_title": "Reviewed source",
        "source_publisher": "Publisher",
        "source_url": "https://example.invalid/source",
        "source_attribution": "Attribution",
    }
    row.update(overrides)
    return row


def test_build_knowledge_records_requires_content_and_source_approval():
    rows = [
        knowledge_row(),
        knowledge_row(
            record_id="KR-002",
            verified=0,
        ),
        knowledge_row(
            record_id="KR-003",
            source_verified=0,
        ),
        knowledge_row(
            record_id="KR-004",
            content_review_status="pending",
        ),
    ]
    relationships = [
        {"record_id": "KR-001", "verse_id": "78:1"},
    ]

    records = build_knowledge_chroma_records(rows, relationships)

    assert len(records) == 4
    assert records[0]["id"] == "knowledge:KR-001"
    assert records[0]["verified_eligible"] is True
    assert json.loads(records[0]["metadata"]["verse_ids_json"]) == ["78:1"]
    assert all(not row["verified_eligible"] for row in records[1:])


def test_build_knowledge_records_rejects_invalid_verse_reference():
    with pytest.raises(ValueError, match="invalid/out-of-scope"):
        build_knowledge_chroma_records(
            [knowledge_row()],
            [{"record_id": "KR-001", "verse_id": "1:1"}],
        )


class FakeEmbedding:
    def encode_query(self, query):
        return np.array([0.1, 0.2, 0.3], dtype=float)


class FakeCollection:
    def __init__(self, response=None):
        record = build_knowledge_chroma_records(
            [knowledge_row()],
            [{"record_id": "KR-001", "verse_id": "78:1"}],
        )[0]

        self.authorized = {record["id"]: record}

        self.response = response if response is not None else {
            "ids": [[record["id"]]],
            "documents": [[record["document"]]],
            "metadatas": [[dict(record["metadata"])]],
            "distances": [[0.12]],
        }

        self.last_query = None

    def count(self):
        return 100

    def query(self, **kwargs):
        self.last_query = kwargs
        return self.response


class FakeChromaRetriever:
    allow_unverified = False

    def __init__(self, collection):
        self.collection = collection
        self.embedding = FakeEmbedding()

    def _get_embedding_model(self):
        return self.embedding


def test_chroma_knowledge_retriever_filters_verified_category_and_language(monkeypatch):
    collection = FakeCollection()
    adapter = ChromaKnowledgeRetriever(FakeChromaRetriever(collection))

    monkeypatch.setattr(
        adapter,
        "_load_authorized_records",
        lambda: collection.authorized,
    )

    results = adapter.search(
        "Explain Tajweed",
        category="tajweed",
        language="en",
        top_k=3,
    )

    assert len(results) == 1
    assert results[0]["record_id"] == "KR-001"
    assert results[0]["verse_ids"] == ["78:1"]
    assert results[0]["score"] == pytest.approx(0.88)
    assert collection.last_query["where"]["$and"] == [
        {"record_type": {"$eq": "knowledge_record"}},
        {"category": {"$eq": "tajweed"}},
        {"language_code": {"$eq": "en"}},
    ]


def test_chroma_knowledge_retriever_rejects_unverified_rows_even_if_returned(monkeypatch):
    collection = FakeCollection()

    collection.response["metadatas"][0][0]["source_verified"] = False

    adapter = ChromaKnowledgeRetriever(
        FakeChromaRetriever(collection)
    )

    monkeypatch.setattr(
        adapter,
        "_load_authorized_records",
        lambda: collection.authorized,
    )

    assert adapter.search("Explain Tajweed", "tajweed", "en") == []


def test_chroma_knowledge_retriever_refuses_staging_retriever():
    class StagingRetriever(FakeChromaRetriever):
        allow_unverified = True

    with pytest.raises(ValueError, match="staging"):
        ChromaKnowledgeRetriever(StagingRetriever(FakeCollection()))


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.sql = ""

    def execute(self, sql, params):
        self.sql = sql

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def close(self):
        pass


class FakeConnection:
    def __init__(self, rows):
        self.cursor_obj = FakeCursor(rows)

    def cursor(self, dictionary=False):
        assert dictionary is True
        return self.cursor_obj

    def is_connected(self):
        return True

    def close(self):
        pass


def test_mysql_verse_service_returns_only_fully_approved_annotations():

    from test_tajweed_authorization import fixture

    approved = fixture()

    approved["note_en"] = "Synthetic reviewed explanation."

    unverified_source = dict(
        approved,
        source_verified=0,
    )

    service = MySQLVerseService(
        connection_factory=lambda: FakeConnection(
            [approved, unverified_source]
        )
    )

    result = service.lookup("78:1", language="en")

    assert len(result) == 1

    assert result[0]["record_id"] == approved["annotation_id"]

    assert approved["note_en"] in result[0]["snippet"]

    assert result[0]["verified"] is True

    assert result[0]["approved_for_rag"] is True

    assert result[0]["explanation_type"] == "annotation_note"


def test_production_rag_abstains_without_verified_evidence_and_skips_llm():
    class EmptyRetriever:
        def search(self, *args, **kwargs):
            return []

    class EmptyVerseService:
        def lookup(self, *args, **kwargs):
            return []

    class NeverCallLLM:
        def generate(self, *args, **kwargs):
            raise AssertionError("LLM must not be called without eligible evidence.")

    rag = ProductionRAG(
        retriever=EmptyRetriever(),
        verse_service=EmptyVerseService(),
        llm=NeverCallLLM(),
    )
    result = rag.chat("Explain Tajweed")

    assert result["confidence_status"] == "insufficient_evidence"
    assert result["api_attempted"] is False
    assert result["citations"] == []
    assert "cannot verify" in result["answer"].lower()


def test_production_rag_generates_only_with_verified_evidence():
    class ApprovedRetriever:
        def search(self, query, category, language, top_k):
            return [{
                "record_id": "KR-001",
                "category": category,
                "verse_ids": ["78:1"],
                "snippet": "Reviewed Tajweed explanation.",
                "language": language,
                "score": 0.91,
                "source_id": "SRC-001",
                "verified": True,
                "source_verified": True,
                "approved_for_rag": True,
                "content_review_status": "approved",
                "source_title": "Reviewed source",
                "source_url": "https://example.invalid/source",
                "source_attribution": "Attribution",
            }]

    class NeverVerseService:
        def lookup(self, *args, **kwargs):
            return []

    class FakeLLM:
        def generate(self, messages, json_mode=False):
            assert json_mode is True
            return {
                "complete": True,
                "json_valid": True,
                "parsed_json": {
                    "status": "answered",
                    "answer": "This is supported by the reviewed evidence.",
                    "citations": ["SRC-001"],
                },
                "model": "mock-model",
                "request_id": "mock-request",
                "processing_ms": 1,
            }

    rag = ProductionRAG(
        retriever=ApprovedRetriever(),
        verse_service=NeverVerseService(),
        llm=FakeLLM(),
    )
    result = rag.chat("Explain Tajweed")

    assert result["confidence_status"] == "answered"
    assert result["api_attempted"] is True
    assert result["citations"] == ["SRC-001"]
    assert result["evidence_source_ids"] == ["SRC-001"]


def test_indexer_only_writes_approved_records_to_verified_collection():
    class FakeStore:
        def __init__(self):
            self.calls = []
            self.pruned = []

        def upsert_documents(self, collection, ids, docs, metadata, embeddings):
            self.calls.append((collection, list(ids)))

        def get_collection(self, name):
            return FakePruneCollection(name, self.pruned)

    class FakePruneCollection:
        def __init__(self, name, pruned):
            self.name = name
            self.pruned = pruned

        def get(self, where, include):
            assert where == {"record_type": "knowledge_record"}
            return {"ids": ["knowledge:STALE"]}

        def delete(self, ids):
            self.pruned.extend((self.name, item) for item in ids)

    class FakeModel:
        def encode_documents(self, docs, batch_size):
            return np.ones((len(docs), 3), dtype=float)

    rows = [
        knowledge_row(),
        knowledge_row(
            record_id="KR-PENDING",
            content_review_status="pending",
            verified=0,
        ),
    ]
    records = build_knowledge_chroma_records(rows, [])
    store = FakeStore()

    result = index_knowledge_records(records, store, FakeModel())

    assert result["staging_upserted"] == 2
    assert result["verified_upserted"] == 1
    assert ( "quranbuddies_juz30_staging", ["knowledge:KR-001", "knowledge:KR-PENDING"]) in store.calls
    assert ("quranbuddies_juz30_verified", ["knowledge:KR-001"]) in store.calls
    assert store.pruned == [("quranbuddies_juz30_verified", "knowledge:STALE")]


def test_mysql_verse_service_does_not_return_unapproved_verse_text():
    pending = {
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "arabic_text": "pending Arabic text",
        "arabic_text_sha256": "abc",
        "text_edition": "edition",
        "text_version": None,
        "content_review_status": "pending",
        "verified": 0,
        "source_id": "SRC-001",
        "source_title": "Source",
        "source_attribution": "Attribution",
        "source_url": "https://example.invalid",
        "source_verified": 1,
    }
    service = MySQLVerseService(
        connection_factory=lambda: FakeConnection([pending])
    )
    assert service.get_verse("78:1") is None


def test_production_rag_exact_tajweed_uses_mysql_annotation_service():

    from test_tajweed_authorization import fixture

    from ai_engine.tajweed_authorization import (
        build_annotation_evidence,
        build_display_annotation,
    )

    row = fixture()

    class NoSemanticSearch:

        def search(self, *args, **kwargs):

            raise AssertionError(
                "Exact Tajweed must use MySQL."
            )

    class ApprovedVerseService:

        def lookup(self, verse_id, language):

            assert verse_id == "78:1"
            assert language == "en"

            return [
                build_annotation_evidence(
                    row, verse_id, language
                )
            ]

        def get_verse(self, verse_id):

            return {
                "verse_id": verse_id,
                "arabic_text": row["arabic_text"],
                "arabic_text_sha256": row["arabic_text_sha256"],
                "text_edition": row["text_edition"],
                "text_version": row["text_version"],
                "verified": True,
                "source_verified": True,
                "content_review_status": "approved",
            }

        def get_annotations(self, verse_id):

            return [
                build_display_annotation(
                    row, verse_id
                )
            ]

    class FakeLLM:

        def generate(self, messages, json_mode=False):

            assert json_mode is True

            return {
                "complete": True,
                "json_valid": True,
                "finish_reason": "stop",
                "truncated": False,
                "parsed_json": {
                    "status": "answered",
                    "answer": "Synthetic reviewed explanation.",
                    "citations": [row["source_id"]],
                },
            }

    rag = ProductionRAG(
        retriever=NoSemanticSearch(),
        verse_service=ApprovedVerseService(),
        llm=FakeLLM(),
    )

    result = rag.chat("Explain Tajweed for 78:1")

    assert result["route"] == "exact_verse"
    assert result["confidence_status"] == "answered"
    assert result["api_attempted"] is True

    assert len(result["verses"]) == 1

    assert result["verses"][0]["arabic_text"] == row["arabic_text"]

    assert len(result["tajweed_annotations"]) == 1

    annotation = result["tajweed_annotations"][0]

    assert annotation["annotation_id"] == row["annotation_id"]

    assert annotation["approved_for_public_display"] is True

    assert annotation["start_offset"] == row["start_offset"]

    assert annotation["end_offset"] == row["end_offset"]

    assert annotation["offset_unit"] == "utf16"

    assert annotation["reviewed_phrase"] == row["reviewed_phrase"]


