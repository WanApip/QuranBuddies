"""MySQL-backed exact-verse and reviewed Tajweed evidence service.

MySQL is authoritative. This service fails closed: verse and annotation content
is returned only when the content, its source, and required parent records have
passed the configured review checks.
"""
from __future__ import annotations

from typing import Any

from .evidence_formatter import valid_verse_id
from .quran_live_authorization import valid_arabic_integrity
from .tajweed_authorization import approved_flag



APPROVED_STATUS = "approved"


class MySQLVerseService:
    def __init__(self, connection_factory=None):
        if connection_factory is None:
            from backend.db import get_db_connection
            connection_factory = get_db_connection
        self.connection_factory = connection_factory

    def _read_rows(self, sql, params, *, first):
        import logging
        connection = self.connection_factory()
        cursor = None
        failed = False
        try:
            cursor = connection.cursor(dictionary=True, buffered=True)
            cursor.execute(sql, params)
            return cursor.fetchone() if first else cursor.fetchall()
        except BaseException:
            failed = True
            raise
        finally:
            # Try both closes. Never replace a query error with a cleanup error.
            cleanup_error = None
            for resource in (cursor, connection):
                if resource is None:
                    continue
                try:
                    resource.close()
                except Exception as exc:
                    if cleanup_error is None:
                        cleanup_error = exc
                    logging.getLogger(__name__).warning(
                        "MySQL cleanup failed (%s)", type(exc).__name__
                    )
            if not failed and cleanup_error is not None:
                raise cleanup_error

    def _fetchall(self, sql: str, params: tuple[Any, ...]):
        return self._read_rows(sql, params, first=False)

    def _fetchone(self, sql: str, params: tuple[Any, ...]):
        return self._read_rows(sql, params, first=True)

    def _is_authorized_verse(self, verse: dict, verse_id: str) -> bool:
        if not isinstance(verse, dict) or verse.get("verse_id") != verse_id:
            return False

        if not (
            approved_flag(verse.get("verified"))
            and verse.get("content_review_status") == APPROVED_STATUS
            and approved_flag(verse.get("source_verified"))
        ):
            return False

        integrity_row = dict(verse)
        integrity_row["arabic_source_id"] = verse.get("source_id")
        return valid_arabic_integrity(integrity_row)

    @staticmethod
    def _serialize_verse(verse: dict, translations: list[dict]) -> dict:
        by_language = {}
        for row in translations:
            if not isinstance(row, dict):
                continue

            if row.get("language_code") not in {"en", "ms"}:
                continue

            if not (
                approved_flag(row.get("verified"))
                and approved_flag(row.get("source_verified"))
                and row.get("content_review_status") == APPROVED_STATUS
            ):
                continue

            text = row.get("translation_text")
            source_id = row.get("source_id")
            if (
                not isinstance(text, str)
                or not text.strip()
                or not isinstance(source_id, str)
                or not source_id.strip()
            ):
                continue

            by_language.setdefault(row["language_code"], row)

        return {
            "verse_id": verse["verse_id"],
            "surah_no": int(verse["surah_no"]),
            "ayah_no": int(verse["ayah_no"]),
            "arabic_text": verse["arabic_text"],
            "arabic_text_sha256": verse["arabic_text_sha256"],
            "text_edition": verse["text_edition"],
            "text_version": verse.get("text_version"),
            "translation_en": (
                by_language.get("en", {}).get("translation_text")
            ),
            "translation_ms": (
                by_language.get("ms", {}).get("translation_text")
            ),
            "translations": by_language,
            "source": {
                "source_id": verse["source_id"],
                "title": verse.get("source_title"),
                "attribution": verse.get("source_attribution"),
                "url": verse.get("source_url"),
            },
            "verified": True,
            "source_verified": True,
            "content_review_status": APPROVED_STATUS,
        }

    def get_verse(self, verse_id: str) -> dict | None:
        """Return approved verse text and only approved, source-verified translations."""
        if not valid_verse_id(verse_id):
            raise ValueError("verse_id must be a valid Juz 30 reference.")

        verse = self._fetchone(
            """
            SELECT
                v.verse_id, v.surah_no, v.ayah_no, v.arabic_text,
                v.arabic_text_sha256, v.text_edition, v.text_version, v.scope,
                v.content_review_status, v.verified,
                v.arabic_source_id AS source_id,
                s.title AS source_title, s.attribution AS source_attribution,
                s.source_url, s.verified AS source_verified
            FROM verses AS v
            INNER JOIN sources AS s
                ON s.source_id = v.arabic_source_id
            WHERE v.verse_id = %s
            """,
            (verse_id,),
        )
        if not self._is_authorized_verse(verse, verse_id):
            return None

        translations = self._fetchall(
            """
            SELECT
                t.language_code, t.translation_text, t.footnotes,
                t.translator, t.quranenc_record_id, t.translation_version,
                t.source_id, t.content_review_status, t.verified,
                s.title AS source_title, s.attribution AS source_attribution,
                s.source_url, s.verified AS source_verified
            FROM translations AS t
            INNER JOIN sources AS s
                ON s.source_id = t.source_id
            WHERE t.verse_id = %s
              AND t.language_code IN ('en', 'ms')
              AND t.verified = 1
              AND t.content_review_status = %s
              AND s.verified = 1
            ORDER BY t.language_code, t.translation_id
            """,
            (verse_id, APPROVED_STATUS),
        )

        return self._serialize_verse(verse, translations)

    def get_verses(self, verse_ids: list[str]) -> dict[str, dict]:
        """Load and authorize multiple verses using two database queries."""
        ids = tuple(dict.fromkeys(verse_ids))
        if any(not valid_verse_id(verse_id) for verse_id in ids):
            raise ValueError("verse_ids must contain valid Juz 30 references.")
        if not ids:
            return {}

        placeholders = ", ".join(["%s"] * len(ids))
        verse_rows = self._fetchall(
            f"""
            SELECT
                v.verse_id, v.surah_no, v.ayah_no, v.arabic_text,
                v.arabic_text_sha256, v.text_edition, v.text_version, v.scope,
                v.content_review_status, v.verified,
                v.arabic_source_id AS source_id,
                s.title AS source_title, s.attribution AS source_attribution,
                s.source_url, s.verified AS source_verified
            FROM verses AS v
            INNER JOIN sources AS s
                ON s.source_id = v.arabic_source_id
            WHERE v.verse_id IN ({placeholders})
            """,
            ids,
        )

        authorized = {}
        for verse in verse_rows:
            if (
                isinstance(verse, dict)
                and verse.get("verse_id") in ids
                and self._is_authorized_verse(verse, verse["verse_id"])
            ):
                authorized.setdefault(verse["verse_id"], verse)

        if not authorized:
            return {}

        authorized_ids = tuple(authorized)
        translation_placeholders = ", ".join(
            ["%s"] * len(authorized_ids)
        )
        translation_rows = self._fetchall(
            f"""
            SELECT
                t.verse_id, t.language_code, t.translation_text, t.footnotes,
                t.translator, t.quranenc_record_id, t.translation_version,
                t.source_id, t.content_review_status, t.verified,
                s.title AS source_title, s.attribution AS source_attribution,
                s.source_url, s.verified AS source_verified
            FROM translations AS t
            INNER JOIN sources AS s
                ON s.source_id = t.source_id
            WHERE t.verse_id IN ({translation_placeholders})
              AND t.language_code IN ('en', 'ms')
              AND t.verified = 1
              AND t.content_review_status = %s
              AND s.verified = 1
            ORDER BY t.verse_id, t.language_code, t.translation_id
            """,
            (*authorized_ids, APPROVED_STATUS),
        )

        translations_by_verse = {}
        for row in translation_rows:
            if isinstance(row, dict) and row.get("verse_id") in authorized:
                translations_by_verse.setdefault(
                    row["verse_id"], []
                ).append(row)

        return {
            verse_id: self._serialize_verse(
                verse,
                translations_by_verse.get(verse_id, []),
            )
            for verse_id, verse in authorized.items()
        }


    def lookup(
        self,
        verse_id: str,
        language: str = "en",
    ) -> list[dict]:

        """Return currently authorized Tajweed evidence."""

        from .mysql_tajweed_service import MySQLTajweedService

        if not valid_verse_id(verse_id):
            raise ValueError(
                "verse_id must be a valid Juz 30 reference."
            )

        language = (language or "").strip().lower()

        if language not in {"en", "ms"}:
            raise ValueError(
                "language must be en or ms."
            )

        service = MySQLTajweedService(
            connection_factory=self.connection_factory
        )

        return service.lookup(
            verse_id,
            language,
        )

    def get_annotations(self, verse_id: str) -> list[dict]:

        """Return currently approved highlighting annotations."""

        from .mysql_tajweed_service import MySQLTajweedService

        service = MySQLTajweedService(
            connection_factory=self.connection_factory
        )

        return service.get_annotations(verse_id)

    def get_annotations_for_verses(
        self,
        verse_ids: list[str],
    ) -> dict[str, list[dict]]:
        """Return approved highlighting annotations for multiple verses."""
        from .mysql_tajweed_service import MySQLTajweedService

        service = MySQLTajweedService(
            connection_factory=self.connection_factory
        )

        return service.get_annotations_for_verses(verse_ids)
