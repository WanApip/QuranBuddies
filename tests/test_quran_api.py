import pytest

from backend import app as app_module


class FakeRetriever:
    def __init__(self):
        self.collection_name = "quranbuddies_juz30_verified"
        self.last_language = "NOT_CALLED"
        self.last_top_k = None

    def search(self, query, top_k=3, language=None):
        self.last_language = language
        self.last_top_k = top_k
        return [{
            "record_id": "translation:78:1:en:SRC:1",
            "verse_id": "78:1",
            "surah_no": 78,
            "ayah_no": 1,
            "language": language or "en",
            "snippet": "About what are they asking one another?",
            "score": 0.9509123,
            "source_id": "SRC-EN",
            "source_title": "English source",
            "source_publisher": "Publisher",
            "source_url": "https://example.org/source",
            "source_attribution": "Source attribution",
            "translator": "Translator",
            "quranenc_record_id": "QENC-78-1",
            "footnotes": None,
            "verified": True,
            "content_review_status": "approved",
            "scope": "Juz 30",
        }]

    def get_arabic_text(self, verse_id):
        assert verse_id == "78:1"
        return "عَمَّ يَتَسَاءَلُونَ"


@pytest.fixture
def client(monkeypatch):
    app_module.app.config.update(TESTING=True)
    app_module.get_quran_retriever.cache_clear()

    created = {}

    def fake_get_retriever():
        retriever = FakeRetriever()
        created["retriever"] = retriever
        return retriever

    monkeypatch.setattr(app_module, "get_quran_retriever", fake_get_retriever)
    with app_module.app.test_client() as test_client:
        yield test_client, created


def test_existing_health_endpoint_remains_available(client):
    test_client, _ = client
    response = test_client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "healthy"


def test_search_requires_json_object(client):
    test_client, _ = client
    response = test_client.post("/api/quran/search", data="not json")
    assert response.status_code == 400
    assert response.get_json()["status"] == "error"


def test_search_requires_nonempty_query(client):
    test_client, _ = client
    response = test_client.post(
        "/api/quran/search",
        json={"query": "   "}
    )
    assert response.status_code == 400


@pytest.mark.parametrize("language", ["en", "ms", "ar", "all"])
def test_search_accepts_supported_languages(client, language):
    test_client, created = client
    response = test_client.post(
        "/api/quran/search",
        json={"query": "What are they asking?", "language": language, "top_k": 3}
    )
    assert response.status_code == 200
    expected_filter = None if language == "all" else language
    assert created["retriever"].last_language == expected_filter


def test_search_rejects_unsupported_language(client):
    test_client, _ = client
    response = test_client.post(
        "/api/quran/search",
        json={"query": "question", "language": "fr"}
    )
    assert response.status_code == 400


@pytest.mark.parametrize("top_k", [0, 11, True, "3", 1.5])
def test_search_rejects_invalid_top_k(client, top_k):
    test_client, _ = client
    response = test_client.post(
        "/api/quran/search",
        json={"query": "question", "top_k": top_k}
    )
    assert response.status_code == 400


def test_search_uses_verified_retriever_and_returns_arabic_source_metadata(client):
    test_client, created = client
    response = test_client.post(
        "/api/quran/search",
        json={"query": "What are they asking?", "language": "en"}
    )
    data = response.get_json()

    assert response.status_code == 200
    assert data["collection"] == "quranbuddies_juz30_verified"
    assert data["count"] == 1

    result = data["results"][0]
    assert result["verse_id"] == "78:1"
    assert result["arabic_text"] == "عَمَّ يَتَسَاءَلُونَ"
    assert result["text"] == "About what are they asking one another?"
    assert result["source"]["source_id"] == "SRC-EN"
    assert result["verification"]["verified"] is True
    assert result["similarity"] == 0.950912


def test_nonproduction_search_route_is_not_registered(client):
    test_client, _ = client
    response = test_client.post(
        "/api/dev/quran/search",
        json={"query": "question", "language": "ms"}
    )
    assert response.status_code == 404


def test_query_length_is_limited(client):
    test_client, _ = client
    response = test_client.post(
        "/api/quran/search",
        json={"query": "x" * 501}
    )
    assert response.status_code == 400
