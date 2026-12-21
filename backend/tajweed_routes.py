"""Authorized Tajweed highlighting API."""

from flask import Blueprint, jsonify, current_app

from backend.reader_routes import AYAH_COUNTS, public_verse

from ai_engine.mysql_verse_service import MySQLVerseService

from ai_engine.tajweed_integrity import extract_utf16_phrase


def public_annotation(row, verse):

    if not isinstance(row, dict):
        return None

    if not isinstance(verse, dict):
        return None

    if row.get("verified") is not True:
        return None

    if row.get("approved_for_public_display") is not True:
        return None

    if row.get("verse_id") != verse.get("verse_id"):
        return None

    if row.get("offset_unit") != "utf16":
        return None

    if row.get("start_inclusive") is not True:
        return None

    if row.get("end_exclusive") is not True:
        return None

    for field in ["text_edition", "text_version"]:

        if row.get(field) != verse.get(field):
            return None

    if (
        row.get("verse_text_sha256")
        != verse.get("arabic_text_sha256")
    ):
        return None

    for field in [
        "annotation_id",
        "rule_id",
        "source_id",
        "reviewed_phrase",
        "verse_text_sha256",
    ]:

        value = row.get(field)

        if not isinstance(value, str) or not value.strip():
            return None

    try:

        phrase = extract_utf16_phrase(
            verse["arabic_text"],
            row.get("start_offset"),
            row.get("end_offset"),
        )

    except (ValueError, KeyError, TypeError):

        return None

    if phrase != row["reviewed_phrase"]:
        return None

    allowed_fields = [
        "annotation_id",
        "verse_id",
        "rule_id",
        "rule_name_en",
        "rule_name_ms",
        "description_en",
        "description_ms",
        "note_en",
        "note_ms",
        "start_offset",
        "end_offset",
        "offset_unit",
        "start_inclusive",
        "end_exclusive",
        "reviewed_phrase",
        "text_edition",
        "text_version",
        "verse_text_sha256",
        "source_id",
        "source_title",
        "source_url",
        "source_attribution",
        "verified",
        "approved_for_public_display",
    ]

    return {
        field: row.get(field)
        for field in allowed_fields
    }


def create_tajweed_blueprint(*, service_factory=None):

    factory = (
        service_factory
        if service_factory is not None
        else MySQLVerseService
    )

    blueprint = Blueprint("quran_tajweed", __name__)

    @blueprint.get("/api/quran/surahs/<int:surah_no>/tajweed")
    def read_tajweed(surah_no):

        expected = AYAH_COUNTS.get(surah_no)

        if expected is None:

            return jsonify({
                "status": "error",
                "message": "Only Juz 30 Surahs are supported.",
            }), 400

        try:

            service = factory()

            annotations = []
            seen = set()
            verse_ids = [
                f"{surah_no}:{ayah}"
                for ayah in range(1, expected + 1)
            ]

            records = service.get_verses(verse_ids)
            verses = {}

            for verse_id in verse_ids:

                verse = public_verse(
                    records.get(verse_id),
                    verse_id,
                )

                if verse is not None:
                    verses[verse_id] = verse

            annotations_by_verse = (
                service.get_annotations_for_verses(
                    list(verses)
                )
                if verses
                else {}
            )

            for verse_id, verse in verses.items():

                for row in annotations_by_verse.get(verse_id, []):
                    annotation = public_annotation(
                        row,
                        verse,
                    )

                    if annotation is None:
                        continue

                    identifier = annotation["annotation_id"]

                    if identifier in seen:
                        raise ValueError(
                            "Duplicate annotation identifier."
                        )

                    seen.add(identifier)

                    annotations.append(annotation)

            response = jsonify({
                "status": "success",
                "scope": "Juz 30",
                "surah_no": surah_no,
                "count": len(annotations),
                "offset_unit": "utf16",
                "annotations": annotations,
                "content_status": (
                    "available"
                    if annotations
                    else "unavailable"
                ),
            })

            response.headers["Cache-Control"] = "no-store"

            return response, 200

        except Exception:

            current_app.logger.exception(
                "Tajweed annotation retrieval failed"
            )

            return jsonify({
                "status": "unavailable",
                "message": "Unable to load Tajweed annotations.",
            }), 503

    return blueprint
