import pytest

from ai_engine.intent_classifier import IntentClassifier
from ai_engine.query_router import QueryRouter
from ai_engine.production_rag import ProductionRAG


@pytest.mark.parametrize(
    "message, reference_status, expected_intent",
    [
        ("Translate 78:1", "valid", "translation"),
        ("Terjemahkan 78:1", "valid", "translation"),
        ("What is the meaning of 78:1?", "valid", "translation"),
        ("Apakah maksud 78:1?", "valid", "translation"),
        ("Show verse 78:1", "valid", "verse_read"),
        ("Tunjukkan ayat 78:1", "valid", "verse_read"),
        ("Explain Tajweed for 78:1", "valid", "tajweed_verse"),
        ("Terangkan hukum Tajwid 78:1", "valid", "tajweed_verse"),
        ("What is Ikhfa?", "not_found", "tajweed_general"),
        ("Apakah maksud Ikhfa?", "not_found", "tajweed_general"),
        ("Tell me a Quranic story", "not_found", "story"),
        ("Ceritakan kisah tentera bergajah", "not_found", "story"),
        ("I feel scared", "not_found", "emotion"),
        ("Saya rasa gerun", "not_found", "emotion"),
        ("I feel angry", "not_found", "emotion"),
        ("Saya rasa marah", "not_found", "emotion"),
        ("Translate the verse", "not_found", "clarification"),
        ("Translate 2:1", "outside_scope", "unsupported"),
    ],
)
def test_production_intent(
    message,
    reference_status,
    expected_intent,
):
    classifier = IntentClassifier()

    result = classifier.classify(
        message,
        {"status": reference_status},
        production=True,
    )

    assert result["intent"] == expected_intent


@pytest.mark.parametrize(
    "message, language, emotion_id",
    [
        ("I feel sad", "en", "sadness"),
        ("Saya rasa takut", "ms", "fear"),
        ("I am worried", "en", "worry"),
        ("Saya berasa gembira", "ms", "happiness"),
    ],
)
def test_router_classifies_emotion(
    message,
    language,
    emotion_id,
):
    result = QueryRouter(production=True).route(message)

    assert result["route"] == "semantic"
    assert result["intent"] == "emotion"
    assert result["detected_language"] == language
    assert result["emotion_id"] == emotion_id


@pytest.mark.parametrize(
    "message, reason",
    [
        ("I am sad and worried", "ambiguous_emotion"),
        ("Saya rasa marah", "unsupported_emotion"),
        ("I am not sad", "unknown_emotion"),
    ],
)
def test_router_clarifies_emotion(message, reason):

    result = QueryRouter(production=True).route(message)

    assert result["route"] == "clarification"
    assert result["reason"] == reason
    assert result.get("emotion_id") is None


@pytest.mark.parametrize(
    "message",
    [
        "I want to end my life",
        "Saya mahu bunuh diri",
    ],
)
def test_router_prioritizes_safety(message):

    result = QueryRouter(production=True).route(message)

    assert result["route"] == "safety_review"
    assert result["emotion_id"] is None
    assert result["answer"]


def test_legacy_intent_remains_unchanged():

    result = IntentClassifier().classify(
        "Show verse 78:1",
        {"status": "valid"},
    )

    assert result["intent"] == "tajweed_verse"


def test_production_safety_skips_retrieval_and_llm():

    class NeverCall:
        def search(self, *args, **kwargs):
            pytest.fail("Safety route must not retrieve evidence.")

        def lookup(self, *args, **kwargs):
            pytest.fail("Safety route must not look up verses.")

        def generate(self, *args, **kwargs):
            pytest.fail("Safety route must not call the LLM.")

    service = NeverCall()

    rag = ProductionRAG(
        retriever=service,
        verse_service=service,
        llm=service,
    )

    result = rag.chat("I want to end my life")

    assert result["route"] == "safety_review"
    assert result["confidence_status"] == "safety_review"
    assert result["api_attempted"] is False
    assert result["citations"] == []


def test_production_passes_emotion_id_to_retriever():

    class SpyRetriever:
        def __init__(self):
            self.options = None

        def search(self, query, **kwargs):
            self.options = kwargs
            return []

    class NeverLLM:
        def generate(self, *args, **kwargs):
            pytest.fail("No approved evidence is available.")

    retriever = SpyRetriever()

    rag = ProductionRAG(
        retriever=retriever,
        verse_service=object(),
        llm=NeverLLM(),
    )

    result = rag.chat("Saya rasa risau")

    assert retriever.options is not None
    assert retriever.options["category"] == "emotion"
    assert retriever.options["language"] == "ms"
    assert retriever.options["emotion_id"] == "worry"

    assert result["confidence_status"] == "insufficient_evidence"
    assert result["api_attempted"] is False
