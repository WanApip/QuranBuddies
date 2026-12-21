import pytest

from ai_engine.query_router import QueryRouter
from ai_engine.language_detector import LanguageDetector


@pytest.mark.parametrize(
    "message, language, intent, route",
    [
        (
            "Translate 78:1",
            "en", "translation", "exact_verse"
        ),
        (
            "Translation 78:1",
            "en", "translation", "exact_verse"
        ),
        (
            "Terjemah 78:1",
            "ms", "translation", "exact_verse"
        ),
        (
            "Terjemahan 78:1",
            "ms", "translation", "exact_verse"
        ),
        (
            "Terjemahkan 78:1",
            "ms", "translation", "exact_verse"
        ),
        (
            "Read verse 78:1",
            "en", "verse_read", "exact_verse"
        ),
        (
            "Baca ayat 78:1",
            "ms", "verse_read", "exact_verse"
        ),
        (
            "Translate 2:1",
            "en", "unsupported", "abstain"
        ),
        (
            "Terjemah 2:1",
            "ms", "unsupported", "abstain"
        ),
        (
            "Translate the verse",
            "en", "clarification", "clarification"
        ),
    ],
)
def test_production_language_routing(
    message,
    language,
    intent,
    route,
):

    result = QueryRouter(
        production=True
    ).route(message)

    assert result["detected_language"] == language
    assert result["intent"] == intent
    assert result["route"] == route


def test_production_vocabulary_preserves_legacy_detector():

    original_english = set(
        LanguageDetector.ENGLISH_MARKERS
    )

    original_malay = set(
        LanguageDetector.MALAY_MARKERS
    )

    QueryRouter(production=True)

    assert LanguageDetector.ENGLISH_MARKERS == original_english
    assert LanguageDetector.MALAY_MARKERS == original_malay

    legacy = QueryRouter()

    result = legacy.route("Translate 78:1")

    assert result["detected_language"] is None


def test_language_neutral_reference_requires_clarification():

    result = QueryRouter(
        production=True
    ).route("78:1")

    assert result["detected_language"] is None
    assert result["route"] == "clarification"
