from unittest.mock import Mock

import pytest

from flask import Flask

from backend.reader_routes import (
    AYAH_COUNTS,
    create_reader_blueprint,
)


@pytest.fixture
def setup():

    service = Mock()

    service.get_verse.return_value = None
    service.get_verses.side_effect = lambda verse_ids: {
        verse_id: service.get_verse(verse_id)
        for verse_id in verse_ids
    }

    app = Flask(__name__)

    app.config["TESTING"] = True

    app.register_blueprint(
        create_reader_blueprint(
            service_factory=lambda: service
        )
    )

    return app.test_client(), service


def synthetic_verse():

    return {
        "verse_id": "78:1",
        "arabic_text": "Synthetic UI testing text.",
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
        "source": {
            "source_id": "TEST-AR",
            "title": "Synthetic source",
        },
        "translations": {
            "en": {
                "language_code": "en",
                "translation_text": "Synthetic translation.",
                "source_id": "TEST-EN",
                "source_title": "Synthetic English source",
                "verified": True,
                "source_verified": True,
                "content_review_status": "approved",
            }
        },
    }


def test_juz30_directory_counts():

    assert len(AYAH_COUNTS) == 37

    assert sum(AYAH_COUNTS.values()) == 564


@pytest.mark.parametrize(
    "surah_no",
    range(78, 115),
)
def test_pending_content_not_displayed(setup, surah_no):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah_no}/verses"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["status"] == "success"
    assert data["surah_no"] == surah_no
    assert data["count"] == 0
    assert data["verses"] == []
    assert data["complete"] is False

    assert data["content_status"] == "unavailable"

    assert service.get_verse.call_count == AYAH_COUNTS[surah_no]
    service.get_verses.assert_called_once()

    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "surah_no",
    [0, 1, 2, 77, 115, 999],
)
def test_invalid_surah(setup, surah_no):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah_no}/verses"
    )

    assert response.status_code == 400

    service.get_verse.assert_not_called()


def test_authorized_service_result(setup):

    client, service = setup

    service.get_verse.side_effect = (
        lambda verse_id:
        synthetic_verse() if verse_id == "78:1" else None
    )

    response = client.get(
        "/api/quran/surahs/78/verses"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["count"] == 1

    verse = data["verses"][0]

    assert verse["verse_id"] == "78:1"

    assert verse["translation_en"] == "Synthetic translation."

    assert verse["translation_ms"] is None

    assert verse["translation_sources"]["en"]["source_id"] == "TEST-EN"

    assert verse["arabic_source"]["source_id"] == "TEST-AR"

    assert data["complete"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("source_verified", False),
        ("content_review_status", "pending"),
        ("verse_id", "79:1"),
        ("arabic_text", ""),
        ("source", {}),
    ],
)
def test_invalid_service_result_excluded(setup, field, value):

    client, service = setup

    row = synthetic_verse()
    row[field] = value

    service.get_verse.return_value = row

    response = client.get(
        "/api/quran/surahs/78/verses"
    )

    assert response.status_code == 200

    assert response.get_json()["verses"] == []


def test_pending_translation_excluded(setup):

    client, service = setup

    row = synthetic_verse()

    row["translations"]["en"]["verified"] = False

    service.get_verse.side_effect = (
        lambda verse_id:
        row if verse_id == "78:1" else None
    )

    response = client.get(
        "/api/quran/surahs/78/verses"
    )

    verse = response.get_json()["verses"][0]

    assert verse["translation_en"] is None

    assert verse["translation_sources"] == {}


def test_reader_hides_database_exception(setup):

    client, service = setup

    service.get_verse.side_effect = RuntimeError(
        "Private synthetic database error"
    )

    response = client.get(
        "/api/quran/surahs/78/verses"
    )

    assert response.status_code == 503

    assert "Private synthetic database error" not in (
        response.get_data(as_text=True)
    )
