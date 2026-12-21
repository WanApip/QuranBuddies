from unittest.mock import Mock
import hashlib

import pytest

from flask import Flask

from backend.tajweed_routes import (
    create_tajweed_blueprint,
    public_annotation,
)

from test_tajweed_authorization import fixture

from ai_engine.tajweed_authorization import build_display_annotation


def records():

    row = fixture()

    verse = {
        "verse_id": row["verse_id"],
        "arabic_text": row["arabic_text"],
        "arabic_text_sha256": row["arabic_text_sha256"],
        "text_edition": row["text_edition"],
        "text_version": row["text_version"],
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
        "source": {
            "source_id": row["arabic_source_id"],
            "title": "Synthetic test source",
        },
    }

    annotation = build_display_annotation(
        row, "78:1"
    )

    assert annotation is not None

    return verse, annotation


def test_authorized_annotation():

    verse, annotation = records()

    result = public_annotation(annotation, verse)

    assert result is not None
    assert result["annotation_id"] == annotation["annotation_id"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("approved_for_public_display", False),
        ("approved_for_public_display", 1),
        ("verse_id", "79:1"),
        ("offset_unit", "codepoint"),
        ("start_inclusive", False),
        ("end_exclusive", False),
        ("text_edition", "Different edition"),
        ("text_version", "Different version"),
        ("verse_text_sha256", "a" * 64),
        ("reviewed_phrase", "Incorrect phrase"),
        ("start_offset", -1),
        ("end_offset", 999),
        ("start_offset", True),
        ("source_id", ""),
        ("annotation_id", ""),
    ],
)
def test_invalid_annotation_rejected(field, value):

    verse, annotation = records()

    annotation[field] = value

    assert public_annotation(annotation, verse) is None


@pytest.fixture
def setup():

    service = Mock()
    service.get_verse.return_value = None
    service.get_annotations.return_value = []
    service.get_verses.side_effect = lambda verse_ids: {
        verse_id: service.get_verse(verse_id)
        for verse_id in verse_ids
    }
    service.get_annotations_for_verses.side_effect = lambda verse_ids: {
        verse_id: service.get_annotations(verse_id)
        for verse_id in verse_ids
    }

    app = Flask(__name__)
    app.config["TESTING"] = True

    app.register_blueprint(
        create_tajweed_blueprint(
            service_factory=lambda: service
        )
    )

    return app.test_client(), service


@pytest.mark.parametrize("surah", range(78, 115))
def test_pending_tajweed_isolation(setup, surah):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah}/tajweed"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["count"] == 0
    assert data["annotations"] == []
    assert data["offset_unit"] == "utf16"

    service.get_annotations.assert_not_called()


@pytest.mark.parametrize("surah", [0, 2, 77, 115, 999])
def test_outside_scope(setup, surah):

    client, service = setup

    response = client.get(
        f"/api/quran/surahs/{surah}/tajweed"
    )

    assert response.status_code == 400

    service.get_verse.assert_not_called()


def test_authorized_annotation_returned(setup):

    client, service = setup

    verse, annotation = records()

    service.get_verse.side_effect = (
        lambda ref: verse if ref == "78:1" else None
    )

    service.get_annotations.return_value = [annotation]

    response = client.get(
        "/api/quran/surahs/78/tajweed"
    )

    assert response.status_code == 200
    assert response.get_json()["count"] == 1
    service.get_verses.assert_called_once()
    service.get_annotations_for_verses.assert_called_once_with(
        ["78:1"]
    )

    assert response.headers["Cache-Control"] == "no-store"


def test_duplicate_annotations_fail_closed(setup):

    client, service = setup

    verse, annotation = records()

    service.get_verse.side_effect = (
        lambda ref: verse if ref == "78:1" else None
    )

    service.get_annotations.return_value = [
        annotation, annotation
    ]

    response = client.get(
        "/api/quran/surahs/78/tajweed"
    )

    assert response.status_code == 503


def test_database_error_hidden(setup):

    client, service = setup

    service.get_verse.side_effect = RuntimeError(
        "PRIVATE TEST ERROR"
    )

    response = client.get(
        "/api/quran/surahs/78/tajweed"
    )

    assert response.status_code == 503

    assert "PRIVATE TEST ERROR" not in (
        response.get_data(as_text=True)
    )
