from unittest.mock import Mock

import pytest

from flask import Flask

from backend.feelings_routes import (
    SUPPORTED_EMOTIONS,
    public_mapping,
    MySQLFeelingsService,
    create_feelings_blueprint,
)


def synthetic_mapping():

    return {
        "mapping_id": "TEST-MAPPING-001",
        "emotion_id": "sadness",
        "title_en": "Synthetic theme",
        "title_ms": "Tema sintetik",
        "explanation_en": "Synthetic reflection.",
        "explanation_ms": "Penghayatan sintetik.",
        "reference_range": "93:1-2",
        "source_id": "TEST-SOURCE",
        "verified": 1,
        "emotion_verified": 1,
        "emotion_source_verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
        "provenance_count": 1,
        "approved_provenance_count": 1,
    }


def test_supported_emotions():

    assert SUPPORTED_EMOTIONS == {
        "worry", "sadness", "fear", "happiness"
    }


def test_authorized_mapping():

    result = public_mapping(
        synthetic_mapping(),
        ["93:1", "93:2"],
        "sadness",
        93,
    )

    assert result is not None
    assert result["verified"] is True
    assert result["approved_for_public_display"] is True

    assert result["selected_verse_ids"] == [
        "93:1", "93:2"
    ]


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("verified", "1"),
        ("emotion_verified", 0),
        ("emotion_source_verified", 0),
        ("source_verified", 0),
        ("content_review_status", "pending"),
        ("provenance_count", 0),
        ("provenance_count", 2),
        ("approved_provenance_count", 0),
        ("approved_provenance_count", 2),
        ("emotion_id", "fear"),
        ("mapping_id", ""),
        ("title_en", ""),
        ("title_ms", None),
        ("explanation_en", ""),
        ("explanation_ms", None),
        ("reference_range", ""),
        ("source_id", ""),
    ],
)
def test_invalid_mapping_excluded(field, value):

    row = synthetic_mapping()

    row[field] = value

    assert public_mapping(
        row,
        ["93:1"],
        "sadness",
        93,
    ) is None


@pytest.mark.parametrize(
    "refs",
    [
        [],
        ["2:1"],
        ["93:99"],
        ["invalid"],
        ["93:1", "93:1"],
        ["78:1"],
        ["93:1", "2:1"],
        [None],
    ],
)
def test_invalid_references_excluded(refs):

    assert public_mapping(
        synthetic_mapping(),
        refs,
        "sadness",
        93,
    ) is None


def test_cross_surah_context_preserved():

    result = public_mapping(
        synthetic_mapping(),
        ["93:1", "78:1"],
        "sadness",
        93,
    )

    assert result["verse_ids"] == [
        "78:1", "93:1"
    ]

    assert result["selected_verse_ids"] == [
        "93:1"
    ]


def test_unavailable_associated_verse_blocks_mapping():

    connection = Mock()
    cursor = connection.cursor.return_value

    cursor.fetchall.side_effect = [
        [synthetic_mapping()],
        [{"verse_id": "93:1"}],
    ]

    verse_service = Mock()

    verse_service.get_verse.return_value = None

    service = MySQLFeelingsService(
        connection_factory=lambda: connection,
        verse_service=verse_service,
    )

    assert service.get_recommendations(
        93, "sadness"
    ) == []

    verse_service.get_verse.assert_called_once_with(
        "93:1"
    )

    cursor.close.assert_called_once()
    connection.close.assert_called_once()


@pytest.fixture
def setup():

    service = Mock()

    service.get_recommendations.return_value = []

    app = Flask(__name__)

    app.config["TESTING"] = True

    app.register_blueprint(
        create_feelings_blueprint(
            service_factory=lambda: service
        )
    )

    return app.test_client(), service


@pytest.mark.parametrize("surah", range(78, 115))
@pytest.mark.parametrize(
    "emotion", sorted(SUPPORTED_EMOTIONS)
)
def test_pending_mapping_isolation(setup, surah, emotion):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah}/feelings",
        query_string={"emotion": emotion},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["count"] == 0
    assert data["recommendations"] == []
    assert data["emotion_id"] == emotion
    assert data["content_status"] == "unavailable"

    assert response.headers["Cache-Control"] == "no-store"

    service.get_recommendations.assert_called_once_with(
        surah, emotion
    )


@pytest.mark.parametrize(
    "emotion",
    ["lonely", "grateful", "sad", "afraid", "", "unknown"],
)
def test_unsupported_emotion(setup, emotion):

    client, service = setup

    response = client.get(
        "/api/quran/surahs/93/feelings",
        query_string={"emotion": emotion},
    )

    assert response.status_code == 400

    service.get_recommendations.assert_not_called()


def test_missing_emotion(setup):

    client, service = setup

    response = client.get(
        "/api/quran/surahs/93/feelings"
    )

    assert response.status_code == 400

    service.get_recommendations.assert_not_called()


def test_duplicate_emotion_parameters(setup):

    client, service = setup

    response = client.get(
        "/api/quran/surahs/93/feelings"
        "?emotion=sadness&emotion=fear"
    )

    assert response.status_code == 400

    service.get_recommendations.assert_not_called()


@pytest.mark.parametrize(
    "surah", [0, 2, 77, 115, 999]
)
def test_outside_scope(setup, surah):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah}/feelings"
        "?emotion=sadness"
    )

    assert response.status_code == 400

    service.get_recommendations.assert_not_called()


def test_database_exception_hidden(setup):

    client, service = setup

    service.get_recommendations.side_effect = RuntimeError(
        "PRIVATE SYNTHETIC ERROR"
    )

    response = client.get(
        "/api/quran/surahs/93/feelings"
        "?emotion=sadness"
    )

    assert response.status_code == 503

    assert "PRIVATE SYNTHETIC ERROR" not in (
        response.get_data(as_text=True)
    )
