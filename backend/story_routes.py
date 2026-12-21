"""Authorized Quranic Stories API for Juz 30."""

from flask import Blueprint, jsonify, current_app

from backend.db import get_db_connection
from backend.reader_routes import AYAH_COUNTS, public_verse

from ai_engine.mysql_verse_service import MySQLVerseService
from ai_engine.tajweed_authorization import approved_flag
from ai_engine.evidence_formatter import valid_verse_id


STORY_QUERY = """
SELECT
    st.story_id,
    st.title_en,
    st.title_ms,
    st.content_en,
    st.content_ms,
    st.lesson_en,
    st.lesson_ms,
    st.source_id,
    st.verified,
    st.content_review_status,
    src.title AS source_title,
    src.source_url,
    src.attribution AS source_attribution,
    src.verified AS source_verified,

    (
        SELECT COUNT(*)
        FROM dataset_record_provenance p
        WHERE p.entity_type = 'story'
          AND p.entity_id = st.story_id
    ) AS provenance_count,

    (
        SELECT COUNT(*)
        FROM dataset_record_provenance p
        WHERE p.entity_type = 'story'
          AND p.entity_id = st.story_id
          AND p.approved_for_public_display = 1
    ) AS approved_provenance_count

FROM stories st

JOIN sources src
    ON src.source_id = st.source_id

WHERE st.verified = 1
  AND st.content_review_status = 'approved'
  AND src.verified = 1

  AND EXISTS (
      SELECT 1
      FROM story_verse_refs svr
      JOIN verses v ON v.verse_id = svr.verse_id
      WHERE svr.story_id = st.story_id
        AND v.surah_no = %s
  )

ORDER BY st.story_id
"""


def nonempty(value):

    return isinstance(value, str) and bool(value.strip())


def public_story(row, references, surah_no):

    if not isinstance(row, dict):
        return None

    if not approved_flag(row.get("verified")):
        return None

    if not approved_flag(row.get("source_verified")):
        return None

    if row.get("content_review_status") != "approved":
        return None

    if row.get("provenance_count") != 1:
        return None

    if row.get("approved_provenance_count") != 1:
        return None

    required = [
        "story_id",
        "title_en",
        "title_ms",
        "content_en",
        "content_ms",
        "lesson_en",
        "lesson_ms",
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

    if not any(
        ref.startswith(f"{surah_no}:")
        for ref in references
    ):
        return None

    refs = sorted(
        references,
        key=lambda ref: tuple(map(int, ref.split(":"))),
    )

    reference_text = ", ".join(refs)

    return {
        "story_id": row["story_id"],
        "surah_no": surah_no,
        "title_en": row["title_en"],
        "title_ms": row["title_ms"],
        "what_happened_en": row["content_en"],
        "what_happened_ms": row["content_ms"],
        "lesson_en": row["lesson_en"],
        "lesson_ms": row["lesson_ms"],
        "reference_en": reference_text,
        "reference_ms": reference_text,
        "verse_ids": refs,
        "source_id": row["source_id"],
        "source_title": row.get("source_title"),
        "source_url": row.get("source_url"),
        "source_attribution": row.get("source_attribution"),
        "verified": True,
        "source_verified": True,
        "approved_for_public_display": True,
        "content_review_status": "approved",
    }


class MySQLStoryService:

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

    def get_stories(self, surah_no):

        connection = self.connection_factory()
        cursor = None

        try:

            cursor = connection.cursor(dictionary=True)

            cursor.execute(STORY_QUERY, (surah_no,))

            candidates = cursor.fetchall()

            result = []
            seen = set()

            for row in candidates:

                cursor.execute("""
                    SELECT verse_id
                    FROM story_verse_refs
                    WHERE story_id = %s
                """, (row["story_id"],))

                refs = [
                    entry["verse_id"]
                    for entry in cursor.fetchall()
                ]

                story = public_story(
                    row, refs, surah_no
                )

                if story is None:
                    continue

                if not all(
                    public_verse(
                        self.verse_service.get_verse(ref),
                        ref,
                    ) is not None
                    for ref in refs
                ):
                    continue

                if story["story_id"] in seen:
                    raise ValueError("Duplicate story identifier.")

                seen.add(story["story_id"])
                result.append(story)

            return result

        finally:

            if cursor is not None:
                cursor.close()

            connection.close()


def create_story_blueprint(*, service_factory=None):

    factory = (
        service_factory
        if service_factory is not None
        else MySQLStoryService
    )

    blueprint = Blueprint("quran_stories", __name__)

    @blueprint.get("/api/quran/surahs/<int:surah_no>/stories")
    def read_stories(surah_no):

        if surah_no not in AYAH_COUNTS:

            return jsonify({
                "status": "error",
                "message": "Only Juz 30 Surahs are supported.",
            }), 400

        try:

            stories = factory().get_stories(surah_no)

            response = jsonify({
                "status": "success",
                "scope": "Juz 30",
                "surah_no": surah_no,
                "count": len(stories),
                "stories": stories,
                "content_status": (
                    "available"
                    if stories
                    else "unavailable"
                ),
            })

            response.headers["Cache-Control"] = "no-store"

            return response, 200

        except Exception:

            current_app.logger.exception(
                "Stories retrieval failed"
            )

            return jsonify({
                "status": "unavailable",
                "message": "Unable to load Quranic stories.",
            }), 503

    return blueprint
