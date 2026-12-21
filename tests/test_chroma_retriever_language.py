import numpy as np
import pytest

from ai_engine.chroma_retriever import ChromaRetriever


class FakeEmbeddingModel:
    def encode_query(self, query):
        assert query == "test query"
        return np.ones(384, dtype=np.float32)


class FakeCollection:
    def __init__(self):
        self.query_kwargs = None

    def count(self):
        return 5

    def query(self, **kwargs):
        self.query_kwargs = kwargs
        return {
            "ids": [["translation:78:1:ms:SRC:1"]],
            "documents": [["Tentang apakah mereka bertanya-tanya?"]],
            "metadatas": [[{
                "record_id": "translation:78:1:ms:SRC:1",
                "record_type": "translation",
                "verse_id": "78:1",
                "language_code": "ms",
                "verified": False,
                "content_review_status": "pending",
            }]],
            "distances": [[0.1]],
        }

    def get(self, ids, include):
        return {"ids": ids, "documents": ["عَمَّ يَتَسَاءَلُونَ"]}


class FakeStore:
    def __init__(self):
        self.collection = FakeCollection()

    def get_collection(self, collection_name):
        self.collection_name = collection_name
        return self.collection


def make_retriever():
    store = FakeStore()
    retriever = ChromaRetriever(
        allow_unverified=True,
        embedding_model=FakeEmbeddingModel(),
        store=store,
    )
    return retriever, store


def test_language_filter_adds_chroma_where_clause():
    retriever, store = make_retriever()
    results = retriever.search("test query", top_k=3, language="ms")
    assert store.collection.query_kwargs["where"] == {
        "$and": [
            {"record_type": {"$in": ["arabic_verse", "translation"]}},
            {"language_code": {"$eq": "ms"}},
        ]
    }
    assert len(results) == 1
    assert results[0]["language"] == "ms"


def test_none_language_searches_all_languages():
    retriever, store = make_retriever()
    retriever.search("test query", top_k=3, language=None)
    assert store.collection.query_kwargs["where"] == {
        "record_type": {"$in": ["arabic_verse", "translation"]}
    }


def test_rejects_unsupported_language():
    retriever, _ = make_retriever()
    with pytest.raises(ValueError, match="language must be one of"):
        retriever.search("test query", language="fr")


def test_get_arabic_companion_text():
    retriever, _ = make_retriever()
    assert retriever.get_arabic_text("78:1") == "عَمَّ يَتَسَاءَلُونَ"
