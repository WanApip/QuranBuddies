from unittest.mock import Mock

import pytest

from flask import Flask

from backend.story_routes import (
    public_story,
    MySQLStoryService,
    create_story_blueprint,
)


def synthetic_story():

    return {
        "story_id": "TEST-STORY-001",
        "title_en": "Synthetic story title",
        "title_ms": "Tajuk kisah sintetik",
        "content_en": "Synthetic story content.",
        "content_ms": "Kandungan kisah sintetik.",
        "lesson_en": "Synthetic educational lesson.",
        "lesson_ms": "Pengajaran sintetik.",
        "source_id": "TEST-SOURCE",
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
        "provenance_count": 1,
        "approved_provenance_count": 1,
    }


def test_authorized_story():

    result = public_story(
        synthetic_story(),
        ["105:1", "105:2"],
        105,
    )

    assert result is not None

    assert result["verified"] is True

    assert result["approved_for_public_display"] is True

    assert result["reference_en"] == "105:1, 105:2"


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("verified", "1"),
        ("source_verified", 0),
        ("content_review_status", "pending"),
        ("provenance_count", 0),
        ("provenance_count", 2),
        ("approved_provenance_count", 0),
        ("approved_provenance_count", 2),
        ("title_en", ""),
        ("title_ms", None),
        ("content_en", ""),
        ("content_ms", None),
        ("lesson_en", ""),
        ("lesson_ms", None),
        ("source_id", ""),
        ("story_id", ""),
    ],
)
def test_invalid_story_excluded(field, value):

    row = synthetic_story()

    row[field] = value

    assert public_story(
        row,
        ["105:1"],
        105,
    ) is None


@pytest.mark.parametrize(
    "references",
    [
        [],
        ["2:1"],
        ["105:99"],
        ["invalid"],
        ["105:1", "105:1"],
        ["78:1"],
        ["105:1", "2:1"],
        [None],
    ],
)
def test_invalid_references_excluded(references):

    assert public_story(
        synthetic_story(),
        references,
        105,
    ) is None


def test_cross_surah_references_preserved():

    result = public_story(
        synthetic_story(),
        ["105:1", "78:1"],
        105,
    )

    assert result["verse_ids"] == [
        "78:1", "105:1"
    ]


def test_service_rejects_unavailable_associated_verse():

    connection = Mock()
    cursor = connection.cursor.return_value

    cursor.fetchall.side_effect = [
        [synthetic_story()],
        [{"verse_id": "105:1"}],
    ]

    verse_service = Mock()

    verse_service.get_verse.return_value = None

    service = MySQLStoryService(
        connection_factory=lambda: connection,
        verse_service=verse_service,
    )

    assert service.get_stories(105) == []

    verse_service.get_verse.assert_called_once_with("105:1")

    cursor.close.assert_called_once()
    connection.close.assert_called_once()


@pytest.fixture
def setup():

    service = Mock()

    service.get_stories.return_value = []

    app = Flask(__name__)

    app.config["TESTING"] = True

    app.register_blueprint(
        create_story_blueprint(
            service_factory=lambda: service
        )
    )

    return app.test_client(), service


@pytest.mark.parametrize(
    "surah",
    range(78, 115),
)
def test_pending_story_isolation(setup, surah):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah}/stories"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["stories"] == []
    assert data["count"] == 0
    assert data["content_status"] == "unavailable"

    assert response.headers["Cache-Control"] == "no-store"

    service.get_stories.assert_called_once_with(surah)


@pytest.mark.parametrize(
    "surah",
    [0, 2, 77, 115, 999],
)
def test_outside_scope(setup, surah):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah}/stories"
    )

    assert response.status_code == 400

    service.get_stories.assert_not_called()


def test_multiple_stories_returned(setup):

    client, service = setup

    first = synthetic_story()

    second = synthetic_story()

    second["story_id"] = "TEST-STORY-002"

    service.get_stories.return_value = [
        public_story(first, ["105:1"], 105),
        public_story(second, ["105:2"], 105),
    ]

    response = client.get(
        "/api/quran/surahs/105/stories"
    )

    assert response.status_code == 200

    assert response.get_json()["count"] == 2


def test_database_exception_hidden(setup):

    client, service = setup

    service.get_stories.side_effect = RuntimeError(
        "PRIVATE SYNTHETIC ERROR"
    )

    response = client.get(
        "/api/quran/surahs/105/stories"
    )

    assert response.status_code == 503

    assert "PRIVATE SYNTHETIC ERROR" not in (
        response.get_data(as_text=True)
    )
