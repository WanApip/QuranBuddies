import pytest

from ai_engine.emotion_classifier import EmotionClassifier
from ai_engine.emotion_metadata import SUPPORTED_EMOTIONS


@pytest.mark.parametrize(
    "text, expected_status, expected_emotion",
    [
        # English emotion classification
        ("I feel sad", "classified", "sadness"),
        ("I feel lonely", "classified", "sadness"),
        ("I am afraid", "classified", "fear"),
        ("I feel scared", "classified", "fear"),
        ("I am worried", "classified", "worry"),
        ("I feel anxious", "classified", "worry"),
        ("I am happy", "classified", "happiness"),
        ("I feel grateful", "classified", "happiness"),

        # Malay emotion classification
        ("Saya rasa sedih", "classified", "sadness"),
        ("Saya rasa kecewa", "classified", "sadness"),
        ("Saya berasa takut", "classified", "fear"),
        ("Saya rasa gerun", "classified", "fear"),
        ("Saya berasa risau", "classified", "worry"),
        ("Saya rasa bimbang", "classified", "worry"),
        ("Saya rasa gembira", "classified", "happiness"),
        ("Saya bersyukur", "classified", "happiness"),

        # Mixed language
        ("Saya feel sad", "classified", "sadness"),
        ("I rasa takut", "classified", "fear"),
        ("Saya feel worried", "classified", "worry"),
        ("I rasa gembira", "classified", "happiness"),

        # Negation
        ("I am not sad", "unknown", None),
        ("Saya tidak takut", "unknown", None),
        ("I am not worried", "unknown", None),
        ("Saya tak gembira", "unknown", None),

        # Contrasting emotions
        ("I am not sad but happy", "classified", "happiness"),
        ("Saya tak takut tetapi risau", "classified", "worry"),

        # Multiple emotions
        ("I am sad and worried", "ambiguous", None),
        ("Saya takut dan sedih", "ambiguous", None),
        ("I feel happy but anxious", "ambiguous", None),
        ("Saya gembira tetapi bimbang", "ambiguous", None),

        # Unsupported emotions
        ("I am angry", "unsupported", None),
        ("Saya rasa marah", "unsupported", None),
        ("I feel jealous", "unsupported", None),
        ("Saya rasa bosan", "unsupported", None),

        # Unknown and invalid inputs
        ("Explain Tajweed", "unknown", None),
        ("Tell me a story", "unknown", None),
        ("", "invalid", None),
        ("   ", "invalid", None),

        # Possible serious distress
        ("I want to end my life", "safety_review", None),
        ("Saya mahu bunuh diri", "safety_review", None),
    ],
)
def test_emotion_classification(
    text,
    expected_status,
    expected_emotion,
):

    classifier = EmotionClassifier()

    result = classifier.classify(text)

    assert result["status"] == expected_status
    assert result["emotion_id"] == expected_emotion

    if result["emotion_id"] is not None:

        assert result["emotion_id"] in SUPPORTED_EMOTIONS

    if result["status"] == "classified":

        assert len(result["candidates"]) == 1

    else:

        assert result["emotion_id"] is None
