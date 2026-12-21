"""Authorized emotion-related Quran recommendations."""

from flask import Blueprint, jsonify, current_app, request

from backend.db import get_db_connection
from backend.reader_routes import AYAH_COUNTS, public_verse

from ai_engine.mysql_verse_service import MySQLVerseService
from ai_engine.tajweed_authorization import approved_flag
from ai_engine.evidence_formatter import valid_verse_id


SUPPORTED_EMOTIONS = frozenset({
    "worry",
    "sadness",
    "fear",
    "happiness",
})


MAPPING_QUERY = """
SELECT
    g.mapping_id,
    g.emotion_id,
    g.title_en,
    g.title_ms,
    g.explanation_en,
    g.explanation_ms,
    g.reference_range,
    g.source_id,
    g.verified,
    g.content_review_status,

    e.verified AS emotion_verified,
    es.verified AS emotion_source_verified,

    s.verified AS source_verified,
    s.title AS source_title,
    s.source_url,
    s.attribution AS source_attribution,

    (
        SELECT COUNT(*)
        FROM dataset_record_provenance p
        WHERE p.entity_type = 'emotion_group'
          AND p.entity_id = g.mapping_id
    ) AS provenance_count,

    (
        SELECT COUNT(*)
        FROM dataset_record_provenance p
        WHERE p.entity_type = 'emotion_group'
          AND p.entity_id = g.mapping_id
          AND p.approved_for_public_display = 1
    ) AS approved_provenance_count

FROM emotion_mapping_groups g

JOIN emotion_labels e
    ON e.emotion_id = g.emotion_id

JOIN sources es
    ON es.source_id = e.source_id

JOIN sources s
    ON s.source_id = g.source_id

WHERE g.emotion_id = %s
  AND g.verified = 1
  AND g.content_review_status = 'approved'
  AND e.verified = 1
  AND es.verified = 1
  AND s.verified = 1

  AND EXISTS (
      SELECT 1
      FROM emotion_mapping_group_verses gv
      JOIN verses v ON v.verse_id = gv.verse_id
      WHERE gv.mapping_id = g.mapping_id
        AND v.surah_no = %s
  )

ORDER BY g.mapping_id
"""


def nonempty(value):

    return isinstance(value, str) and bool(value.strip())


def public_mapping(row, references, emotion, surah_no):

    if not isinstance(row, dict):
        return None

    if emotion not in SUPPORTED_EMOTIONS:
        return None

    if row.get("emotion_id") != emotion:
        return None

    for flag in [
        "verified",
        "emotion_verified",
        "emotion_source_verified",
        "source_verified",
    ]:

        if not approved_flag(row.get(flag)):
            return None

    if row.get("content_review_status") != "approved":
        return None

    if row.get("provenance_count") != 1:
        return None

    if row.get("approved_provenance_count") != 1:
        return None

    required = [
        "mapping_id",
        "title_en",
        "title_ms",
        "explanation_en",
        "explanation_ms",
        "reference_range",
        "source_id",
    ]

    if not all(nonempty(row.get(key)) for key in required):
        return None

    if not isinstance(references, list) or not references:
        return None

    if not all(
        isinstance(ref, str) and valid_verse_id(ref)
        for ref in references
    ):
        return None

    if len(set(references)) != len(references):
        return None

    refs = sorted(
        references,
        key=lambda ref: tuple(map(int, ref.split(":"))),
    )

    selected = [
        ref for ref in refs
        if ref.startswith(f"{surah_no}:")
    ]

    if not selected:
        return None

    return {
        "mapping_id": row["mapping_id"],
        "emotion_id": emotion,
        "title_en": row["title_en"],
        "title_ms": row["title_ms"],
        "explanation_en": row["explanation_en"],
        "explanation_ms": row["explanation_ms"],
        "reference_range": row["reference_range"],
        "verse_ids": refs,
        "selected_verse_ids": selected,
        "source_id": row["source_id"],
        "source_title": row.get("source_title"),
        "source_url": row.get("source_url"),
        "source_attribution": row.get("source_attribution"),
        "verified": True,
        "source_verified": True,
        "approved_for_public_display": True,
        "content_review_status": "approved",
    }


class MySQLFeelingsService:

    def __init__(
        self,
        connection_factory=None,
        verse_service=None,
    ):

        self.connection_factory = (
            connection_factory
            if connection_factory is not None
            else get_db_connection
        )

        self.verse_service = (
            verse_service
            if verse_service is not None
            else MySQLVerseService(
                connection_factory=self.connection_factory
            )
        )

    def get_recommendations(self, surah_no, emotion):

        if surah_no not in AYAH_COUNTS:
            raise ValueError("Invalid Surah.")

        if emotion not in SUPPORTED_EMOTIONS:
            raise ValueError("Unsupported emotion.")

        connection = self.connection_factory()
        cursor = None

        try:

            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                MAPPING_QUERY,
                (emotion, surah_no),
            )

            candidates = cursor.fetchall()

            result = []
            seen = set()
            verse_cache = {}

            for row in candidates:

                cursor.execute("""
                    SELECT verse_id
                    FROM emotion_mapping_group_verses
                    WHERE mapping_id = %s
                """, (row["mapping_id"],))

                refs = [
                    item["verse_id"]
                    for item in cursor.fetchall()
                ]

                mapping = public_mapping(
                    row, refs, emotion, surah_no
                )

                if mapping is None:
                    continue

                authorized = True

                for ref in mapping["verse_ids"]:

                    if ref not in verse_cache:

                        verse_cache[ref] = public_verse(
                            self.verse_service.get_verse(ref),
                            ref,
                        )

                    if verse_cache[ref] is None:

                        authorized = False
                        break

                if not authorized:
                    continue

                identifier = mapping["mapping_id"]

                if identifier in seen:
                    raise ValueError(
                        "Duplicate mapping identifier."
                    )

                seen.add(identifier)

                mapping["verses"] = [
                    verse_cache[ref]
                    for ref in mapping["selected_verse_ids"]
                ]

                result.append(mapping)

            return result

        finally:

            if cursor is not None:
                cursor.close()

            connection.close()


def create_feelings_blueprint(*, service_factory=None):

    factory = (
        service_factory
        if service_factory is not None
        else MySQLFeelingsService
    )

    blueprint = Blueprint(
        "quran_feelings",
        __name__,
    )

    @blueprint.get(
        "/api/quran/surahs/<int:surah_no>/feelings"
    )
    def read_feelings(surah_no):

        if surah_no not in AYAH_COUNTS:

            return jsonify({
                "status": "error",
                "message": "Only Juz 30 Surahs are supported.",
            }), 400

        emotion = request.args.get("emotion")

        if (
            emotion not in SUPPORTED_EMOTIONS
            or len(request.args.getlist("emotion")) != 1
        ):

            return jsonify({
                "status": "error",
                "message": (
                    "Choose worry, sadness, fear or happiness."
                ),
            }), 400

        try:

            records = factory().get_recommendations(
                surah_no, emotion
            )

            response = jsonify({
                "status": "success",
                "scope": "Juz 30",
                "surah_no": surah_no,
                "emotion_id": emotion,
                "count": len(records),
                "recommendations": records,
                "content_status": (
                    "available"
                    if records
                    else "unavailable"
                ),
            })

            response.headers["Cache-Control"] = "no-store"

            return response, 200

        except Exception:

            current_app.logger.exception(
                "Feelings retrieval failed"
            )

            return jsonify({
                "status": "unavailable",
                "message": "Unable to load recommendations.",
            }), 503

    return blueprint
