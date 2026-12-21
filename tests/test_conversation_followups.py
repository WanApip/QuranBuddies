from unittest.mock import Mock

import pytest

from flask import Flask

from ai_engine.conversation_context import Context, resolve
from ai_engine.production_rag import ProductionRAG
from backend.chat_routes import (
    ConversationStore,
    create_chat_blueprint,
)


@pytest.mark.parametrize(
    "message,action,language",
    [
        ("Explain it more simply", "simplify", "en"),
        ("Please make it simpler", "simplify", "en"),
        ("Terangkan dengan lebih mudah", "simplify", "ms"),
        ("Mudahkan penerangan", "simplify", "ms"),
        ("Summarize it", "summarize", "en"),
        ("Ringkaskan jawapan tadi", "summarize", "ms"),
        ("Give me an example", "examples", "en"),
        ("Bagi contoh", "examples", "ms"),
        ("Tell me more", "elaborate", "en"),
        ("Huraikan lagi", "elaborate", "ms"),
        ("In Malay, please", "ms", "ms"),
        ("In English, please", "en", "en"),
        ("Tolong terangkan semula", "simplify", "ms"),
        ("Explain further!", "elaborate", "en"),
    ],
)
def test_followup_recognition(message, action, language):

    context = Context(
        topic="What is Ikhfa?",
        language="en",
        intent="tajweed_general",
    )

    result = resolve(message, context)

    assert result["action"] == action
    assert result["language"] == language
    assert result["query"] == context.topic
    assert result["missing"] is False


@pytest.mark.parametrize(
    "message",
    [
        "Tell me more",
        "Give me an example",
        "In Malay",
        "Next verse",
    ],
)
def test_followup_requires_context(message):

    result = resolve(message, Context())

    assert result["missing"] is True


@pytest.mark.parametrize(
    "intent,query",
    [
        ("translation", "Translate 78:2"),
        ("verse_read", "Read verse 78:2"),
        ("tajweed_verse", "Show Tajweed rules for 78:2"),
    ],
)
def test_next_verse_preserves_supported_intent(intent, query):

    context = Context(
        topic="Previous verse",
        language="en",
        intent=intent,
        verse_id="78:1",
        translation_language="ms",
    )

    result = resolve("Next verse", context)

    assert result["missing"] is False
    assert result["query"] == query

    if intent == "translation":
        assert result["translation_language"] == "ms"


@pytest.mark.parametrize(
    "verse_id",
    [None, "invalid", "2:1", "78:40", "114:6"],
)
def test_invalid_next_verse_context(verse_id):

    context = Context(
        topic="Previous verse",
        intent="verse_read",
        verse_id=verse_id,
    )

    assert resolve("Next verse", context)["missing"] is True


def test_next_verse_rejects_story_context():

    context = Context(
        topic="Previous story",
        intent="story",
        verse_id="78:1",
    )

    assert resolve("Next verse", context)["missing"] is True


def test_new_question_is_not_followup():

    message = "Tell me more about the People of the Elephant"

    context = Context(
        topic="What is Ikhfa?",
        intent="tajweed_general",
    )

    result = resolve(message, context)

    assert result["action"] is None
    assert result["query"] == message


def test_translation_language_switch():

    context = Context(
        topic="Translate 78:1",
        intent="translation",
        language="en",
        verse_id="78:1",
        translation_language="en",
    )

    result = resolve("In Malay, please", context)

    assert result["translation_language"] == "ms"


def test_context_reset():

    context = Context(
        topic="Previous topic",
        language="en",
        intent="translation",
        verse_id="78:1",
        translation_language="ms",
    )

    context.reset()

    assert context == Context()


def make_pipeline():

    retriever = Mock()
    retriever.retriever = None

    retriever.search.side_effect = (
        lambda query, category, language, **kwargs: [
            {
                "record_id": "TEST-FOLLOWUP-001",
                "category": category,
                "language": language,
                "verse_ids": ["78:1"],
                "snippet": "Synthetic reviewed educational content.",
                "source_id": "TEST-SOURCE",
                "verified": True,
                "source_verified": True,
                "approved_for_rag": True,
                "content_review_status": "approved",
            }
        ]
    )

    llm = Mock()

    llm.generate.return_value = {
        "complete": True,
        "json_valid": True,
        "finish_reason": "stop",
        "truncated": False,
        "parsed_json": {
            "status": "answered",
            "answer": "Synthetic educational response.",
            "citations": ["TEST-SOURCE"],
        },
    }

    pipeline = ProductionRAG(
        retriever=retriever,
        verse_service=Mock(),
        llm=llm,
    )

    return pipeline, retriever, llm


@pytest.mark.parametrize(
    "message,instruction",
    [
        ("Explain it more simply", "simpler language"),
        ("Summarize it", "concise summary"),
        ("Give me an example", "explicitly supported"),
        ("Tell me more", "greater detail"),
    ],
)
def test_followup_instruction_reaches_llm(message, instruction):

    pipeline, retriever, llm = make_pipeline()

    context = Context(
        topic="What is Ikhfa?",
        language="en",
        intent="tajweed_general",
    )

    result = pipeline.chat(message, context)

    assert result["confidence_status"] == "answered"

    assert retriever.search.call_args.args[0] == "What is Ikhfa?"

    messages = llm.generate.call_args.args[0]

    assert instruction in messages[-1]["content"]

    assert context.topic == "What is Ikhfa?"


def test_semantic_answer_clears_translation_preference():

    pipeline, _, _ = make_pipeline()

    context = Context(
        topic="Translate 78:1",
        language="en",
        intent="translation",
        verse_id="78:1",
        translation_language="ms",
    )

    result = pipeline.chat("What is Ikhfa?", context)

    assert result["confidence_status"] == "answered"
    assert context.intent == "tajweed_general"
    assert context.translation_language is None


def test_failed_followup_preserves_context():

    pipeline, retriever, llm = make_pipeline()

    retriever.search.side_effect = None
    retriever.search.return_value = []

    context = Context(
        topic="What is Ikhfa?",
        language="en",
        intent="tajweed_general",
    )

    result = pipeline.chat("Tell me more", context)

    assert result["confidence_status"] == "insufficient_evidence"
    assert context.topic == "What is Ikhfa?"

    llm.generate.assert_not_called()


def test_empty_injected_session_store_is_used():

    app = Flask(__name__)

    store = ConversationStore()

    pipeline = Mock()

    pipeline.chat.return_value = {
        "answer": "Synthetic response.",
        "confidence_status": "answered",
    }

    app.register_blueprint(
        create_chat_blueprint(
            pipeline_provider=lambda: pipeline,
            session_store=store,
        )
    )

    assert len(store) == 0

    response = app.test_client().post(
        "/api/chat",
        json={
            "message": "What is Ikhfa?",
            "conversation_id": "qb-injected-store-test",
        },
    )

    assert response.status_code == 200
    assert len(store) == 1

    assert (
        pipeline.chat.call_args.args[1]
        is store.get_or_create(
            "qb-injected-store-test"
        ).context
    )
