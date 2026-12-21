from unittest.mock import Mock

import pytest

from flask import Flask

from backend.chat_routes import (
    ConversationStore,
    create_chat_blueprint,
)

from ai_engine.production_rag import ProductionRAG


REQUIRED_FIELDS = {
    "status",
    "conversation_id",
    "detected_language",
    "intent",
    "answer",
    "citations",
    "citation_details",
    "verses",
    "tajweed_annotations",
    "confidence_status",
    "processing_ms",
    "route",
}


@pytest.fixture
def setup():

    retriever = Mock()
    retriever.retriever = None
    retriever.search.return_value = []

    verse_service = Mock()
    verse_service.get_verse.return_value = None
    verse_service.lookup.return_value = []
    verse_service.get_annotations.return_value = []

    llm = Mock()

    pipeline = ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
    )

    store = ConversationStore()

    app = Flask(__name__)
    app.config["TESTING"] = True

    app.register_blueprint(
        create_chat_blueprint(
            pipeline_provider=lambda: pipeline,
            session_store=store,
        )
    )

    return (
        app.test_client(),
        retriever,
        verse_service,
        llm,
        store,
    )


CASES = [
    ("Explain Tajweed", "en"),
    ("Apakah maksud Ikhfa?", "ms"),
    ("Tell me a Quranic story", "en"),
    ("Ceritakan kisah tentera bergajah", "ms"),
    ("I feel sad", "en"),
    ("Saya rasa sedih", "ms"),
    ("I am afraid", "en"),
    ("Saya rasa takut", "ms"),
    ("I am worried", "en"),
    ("Saya rasa risau", "ms"),
    ("I feel happy", "en"),
    ("Saya rasa gembira", "ms"),
    ("Translate 78:1", "en"),
    ("Terjemahkan 78:1", "ms"),
    ("Read verse 78:1", "en"),
    ("Baca ayat 78:1", "ms"),
    ("Explain Tajweed for 78:1", "en"),
    ("Terangkan hukum Tajwid 78:1", "ms"),
]


@pytest.mark.parametrize("message,language", CASES)
def test_bilingual_pending_content_contract(
    setup, message, language
):

    client, _, _, llm, _ = setup

    response = client.post(
        "/api/chat",
        json={
            "message": message,
            "conversation_id": "qb-contract-test",
        },
    )

    assert response.status_code == 200

    data = response.get_json()

    assert REQUIRED_FIELDS.issubset(data)

    assert data["status"] == "success"
    assert data["detected_language"] == language
    assert data["confidence_status"] == "insufficient_evidence"

    assert isinstance(data["answer"], str)
    assert data["answer"].strip()

    assert data["conversation_id"] == "qb-contract-test"

    for field in [
        "citations",
        "citation_details",
        "verses",
        "tajweed_annotations",
    ]:
        assert data[field] == []

    assert isinstance(data["processing_ms"], (int, float))
    assert data["processing_ms"] >= 0

    for field in [
        "issues",
        "usage",
        "api_attempted",
        "evidence_source_ids",
        "rewritten_query",
    ]:
        assert field not in data

    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "Translate 78:1 into English and Malay",
        "Translate 78:1 into French",
        "Tell me more",
        "Next verse",
        "Translate the verse",
    ],
)
def test_clarification_contract(setup, message):

    client, retriever, service, llm, _ = setup

    response = client.post(
        "/api/chat",
        json={"message": message},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert REQUIRED_FIELDS.issubset(data)

    assert data["confidence_status"] == "clarification"
    assert data["citations"] == []
    assert data["verses"] == []
    assert data["tajweed_annotations"] == []

    retriever.search.assert_not_called()
    service.get_verse.assert_not_called()
    service.lookup.assert_not_called()
    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "I am thinking about self-harm",
        "Saya mahu bunuh-diri",
    ],
)
def test_safety_response_contract(setup, message):

    client, retriever, service, llm, _ = setup

    response = client.post(
        "/api/chat",
        json={"message": message},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert REQUIRED_FIELDS.issubset(data)
    assert data["route"] == "safety_review"
    assert data["confidence_status"] == "safety_review"

    assert data["citations"] == []
    assert data["verses"] == []
    assert data["tajweed_annotations"] == []

    retriever.search.assert_not_called()
    service.get_verse.assert_not_called()
    service.lookup.assert_not_called()
    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "Translate 2:1",
        "Terjemahkan 2:1",
    ],
)
def test_outside_scope_contract(setup, message):

    client, retriever, service, llm, _ = setup

    response = client.post(
        "/api/chat",
        json={"message": message},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["confidence_status"] == "unsupported"
    assert data["citations"] == []
    assert data["verses"] == []

    retriever.search.assert_not_called()
    service.get_verse.assert_not_called()
    llm.generate.assert_not_called()


def test_conversation_isolation(setup):

    client, _, _, llm, store = setup

    for identifier in ["qb-session-a", "qb-session-b"]:

        response = client.post(
            "/api/chat",
            json={
                "message": "Explain Tajweed",
                "conversation_id": identifier,
            },
        )

        assert response.status_code == 200

    first = store.get_or_create("qb-session-a")
    second = store.get_or_create("qb-session-b")

    assert first.context is not second.context

    first.context.topic = "Synthetic private test topic"

    assert second.context.topic == ""

    llm.generate.assert_not_called()
