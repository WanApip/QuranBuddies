import pytest
from flask import Flask

from backend.chat_routes import ConversationStore, create_chat_blueprint


class FakePipeline:
    def __init__(self):
        self.calls = []

    def chat(self, message, context):
        self.calls.append((message, context))
        context.topic = message
        context.language = "ms"
        return {
            "status": "success",
            "detected_language": "ms",
            "intent": "tajweed_general",
            "answer": "Jawapan ujian.",
            "citations": ["SRC-1"],
            "citation_details": [{"source_id": "SRC-1", "title": "Test source"}],
            "verses": [],
            "tajweed_annotations": [],
            "confidence_status": "answered",
            "processing_ms": 12.5,
            "route": "semantic",
            # Internal fields must not leak through the HTTP contract.
            "issues": ["internal-test"],
            "usage": {"request_id": "private"},
        }


@pytest.fixture
def setup_client():
    app = Flask(__name__)
    app.config.update(TESTING=True)
    pipeline = FakePipeline()
    store = ConversationStore()
    app.register_blueprint(
        create_chat_blueprint(
            pipeline_provider=lambda: pipeline,
            session_store=store,
        )
    )
    return app.test_client(), pipeline, store


def test_chat_returns_kimi_contract_fields(setup_client):
    client, pipeline, _ = setup_client
    response = client.post(
        "/api/chat",
        json={
            "message": "Apa itu Ikhfa?",
            "conversation_id": "qb-demo-001",
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["answer"] == "Jawapan ujian."
    assert data["detected_language"] == "ms"
    assert data["intent"] == "tajweed_general"
    assert data["citations"] == ["SRC-1"]
    assert data["citation_details"][0]["source_id"] == "SRC-1"
    assert data["confidence_status"] == "answered"
    assert data["conversation_id"] == "qb-demo-001"
    assert "issues" not in data
    assert "usage" not in data
    assert len(pipeline.calls) == 1


def test_chat_reuses_context_for_same_conversation(setup_client):
    client, pipeline, _ = setup_client
    for message in ("Apa itu Ikhfa?", "Terangkan semula"):
        response = client.post(
            "/api/chat",
            json={"message": message, "conversation_id": "qb-followup"},
        )
        assert response.status_code == 200
    assert pipeline.calls[0][1] is pipeline.calls[1][1]
    assert pipeline.calls[1][1].topic == "Terangkan semula"


def test_chat_uses_separate_context_for_different_conversations(setup_client):
    client, pipeline, _ = setup_client
    for conversation_id in ("qb-one", "qb-two"):
        response = client.post(
            "/api/chat",
            json={"message": "What is Ikhfa?", "conversation_id": conversation_id},
        )
        assert response.status_code == 200
    assert pipeline.calls[0][1] is not pipeline.calls[1][1]


def test_chat_generates_conversation_id_when_omitted(setup_client):
    client, _, _ = setup_client
    response = client.post("/api/chat", json={"message": "Apa itu Ikhfa?"})
    assert response.status_code == 200
    assert response.get_json()["conversation_id"].startswith("qb-")


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        "not an object",
        {},
        {"message": ""},
        {"message": "   "},
        {"message": 123},
        {"message": "x" * 2001},
        {"message": "hello", "conversation_id": ""},
        {"message": "hello", "conversation_id": "bad id"},
        {"message": "hello", "conversation_id": "x" * 101},
    ],
)
def test_chat_rejects_invalid_payloads(setup_client, body):
    client, pipeline, _ = setup_client
    if body is None:
        response = client.post("/api/chat", data="not json")
    elif isinstance(body, str):
        response = client.post("/api/chat", json=body)
    else:
        response = client.post("/api/chat", json=body)
    assert response.status_code == 400
    assert pipeline.calls == []


def test_chat_hides_pipeline_exceptions():
    app = Flask(__name__)
    app.config.update(TESTING=True)

    class BrokenPipeline:
        def chat(self, message, context):
            raise RuntimeError("private database credentials")

    app.register_blueprint(
        create_chat_blueprint(pipeline_provider=lambda: BrokenPipeline())
    )
    response = app.test_client().post(
        "/api/chat",
        json={"message": "What is Ikhfa?", "conversation_id": "qb-safe"},
    )
    assert response.status_code == 503
    assert "private database credentials" not in response.get_data(as_text=True)
    assert response.get_json()["status"] == "unavailable"


def test_session_store_is_bounded():
    store = ConversationStore(ttl_seconds=60, max_sessions=2)
    store.get_or_create("one")
    store.get_or_create("two")
    store.get_or_create("three")
    assert len(store) == 2


def test_chat_accepts_kimi_generated_conversation_id(setup_client):
    client, _, _ = setup_client
    response = client.post(
        "/api/chat",
        json={"message": "Apa itu Ikhfa?", "conversation_id": "qb-1765760000000"},
    )
    assert response.status_code == 200
