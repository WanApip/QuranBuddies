"""Authorized Quran Reader API for Juz 30."""

from flask import Blueprint, jsonify, current_app

from ai_engine.mysql_verse_service import MySQLVerseService
from ai_engine.evidence_formatter import valid_verse_id


AYAH_COUNTS = dict(zip(
    range(78, 115),
    [
        40, 46, 42, 29, 19, 36, 25, 22, 17,
        19, 26, 30, 20, 15, 21, 11, 8, 8,
        19, 5, 8, 8, 11, 11, 8, 3, 9, 5,
        4, 7, 3, 6, 3, 5, 4, 5, 6,
    ],
))


def public_verse(row, verse_id):

    if not isinstance(row, dict):
        return None

    if row.get("verse_id") != verse_id:
        return None

    if (
        row.get("verified") is not True
        or row.get("source_verified") is not True
        or row.get("content_review_status") != "approved"
    ):
        return None

    text = row.get("arabic_text")

    if not isinstance(text, str) or not text.strip():
        return None

    source = row.get("source")

    if not isinstance(source, dict):
        return None

    source_id = source.get("source_id")

    if not isinstance(source_id, str) or not source_id.strip():
        return None

    surah, ayah = map(int, verse_id.split(":"))

    result = {
        "verse_id": verse_id,
        "surah_no": surah,
        "ayah_no": ayah,
        "arabic_text": text,
        "arabic_text_sha256": row.get("arabic_text_sha256"),
        "text_edition": row.get("text_edition"),
        "text_version": row.get("text_version"),
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
        "source_id": source_id,
        "source": source.get("title") or source_id,
        "arabic_source": {
            key: source.get(key)
            for key in ["source_id", "title", "url", "attribution"]
        },
        "translation_en": None,
        "translation_ms": None,
        "translation_sources": {},
    }

    translations = row.get("translations")

    if not isinstance(translations, dict):
        return result

    for language in ["en", "ms"]:

        translation = translations.get(language)

        if not isinstance(translation, dict):
            continue

        if (
            translation.get("verified") not in (True, 1)
            or translation.get("source_verified") not in (True, 1)
            or translation.get("content_review_status") != "approved"
            or translation.get("language_code") != language
        ):
            continue

        value = translation.get("translation_text")
        sid = translation.get("source_id")

        if not isinstance(value, str) or not value.strip():
            continue

        if not isinstance(sid, str) or not sid.strip():
            continue

        result[f"translation_{language}"] = value

        result["translation_sources"][language] = {
            "source_id": sid,
            # Only the approved translations passing the checks above reach here.
            "verified": bool(translation["verified"]),
            "source_verified": bool(translation["source_verified"]),
            "content_review_status": translation["content_review_status"],
            "title": translation.get("source_title") or sid,
            "translator": translation.get("translator"),
            "attribution": translation.get("source_attribution"),
            "url": translation.get("source_url"),
        }

    return result


def create_reader_blueprint(*, service_factory=None):

    factory = (
        service_factory
        if service_factory is not None
        else MySQLVerseService
    )

    blueprint = Blueprint("quran_reader", __name__)

    @blueprint.get("/api/quran/surahs/<int:surah_no>/verses")
    def read_surah(surah_no):

        expected = AYAH_COUNTS.get(surah_no)

        if expected is None:
            return jsonify({
                "status": "error",
                "message": "Only Juz 30 Surahs are supported.",
            }), 400

        try:

            service = factory()
            verses = []

            verse_ids = [
                f"{surah_no}:{ayah}"
                for ayah in range(1, expected + 1)
            ]

            if not all(valid_verse_id(verse_id) for verse_id in verse_ids):
                raise ValueError("Invalid Surah metadata.")

            records = service.get_verses(verse_ids)

            for verse_id in verse_ids:
                item = public_verse(records.get(verse_id), verse_id)
                if item is not None:
                    verses.append(item)

            response = jsonify({
                "status": "success",
                "scope": "Juz 30",
                "surah_no": surah_no,
                "expected_count": expected,
                "count": len(verses),
                "complete": len(verses) == expected,
                "content_status": (
                    "available" if verses else "unavailable"
                ),
                "verses": verses,
            })

            response.headers["Cache-Control"] = "no-store"

            return response, 200

        except Exception:

            current_app.logger.exception(
                "Quran Reader retrieval failed"
            )

            return jsonify({
                "status": "unavailable",
                "message": "Unable to load Quran Reader content.",
            }), 503

    return blueprint
