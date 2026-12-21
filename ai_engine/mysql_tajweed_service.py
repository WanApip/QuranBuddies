"""Read-only MySQL service for authorized Tajweed content."""

from .evidence_formatter import valid_verse_id

from .tajweed_authorization import (
    build_display_annotation,
    build_annotation_evidence,
)


ANNOTATION_QUERY = """
    SELECT
        a.annotation_id,
        a.verse_id,
        a.rule_id,
        a.start_offset,
        a.end_offset,
        a.offset_unit,
        a.text_edition,
        a.reviewed_phrase,
        a.verse_text_sha256,
        a.note_en,
        a.note_ms,
        a.verified,
        a.content_review_status,
        a.source_id,

        v.arabic_text,
        v.arabic_text_sha256,
        v.text_edition AS verse_text_edition,
        v.text_version,
        v.arabic_source_id,
        v.scope,
        v.verified AS verse_verified,
        v.content_review_status AS verse_review_status,

        vs.verified AS verse_source_verified,

        r.rule_name_en,
        r.rule_name_ms,
        r.description_en,
        r.description_ms,
        r.verified AS rule_verified,
        r.source_id AS rule_source_id,

        rs.verified AS rule_source_verified,

        s.verified AS source_verified,
        s.title AS source_title,
        s.source_url,
        s.attribution AS source_attribution,

        p.original_record_json,
        p.approved_for_rag,
        p.approved_for_public_display,

        (
            SELECT COUNT(*)
            FROM dataset_record_provenance pc
            WHERE pc.entity_type = 'tajweed_annotation'
              AND pc.entity_id = a.annotation_id
        ) AS provenance_count

    FROM tajweed_annotations a

    JOIN verses v
        ON v.verse_id = a.verse_id

    JOIN sources vs
        ON vs.source_id = v.arabic_source_id

    JOIN tajweed_rules r
        ON r.rule_id = a.rule_id

    JOIN sources rs
        ON rs.source_id = r.source_id

    JOIN sources s
        ON s.source_id = a.source_id

    LEFT JOIN dataset_record_provenance p
        ON p.entity_type = 'tajweed_annotation'
        AND p.entity_id = a.annotation_id

    WHERE a.verse_id = %s

    ORDER BY
        a.start_offset,
        a.end_offset,
        a.annotation_id
"""


class MySQLTajweedService:

    def __init__(
        self,
        connection_factory=None,
    ):

        if connection_factory is None:

            from backend.db import (
                get_db_connection,
            )

            connection_factory = (
                get_db_connection
            )

        self.connection_factory = (
            connection_factory
        )


    def _fetch_rows(self, verse_id):

        if not valid_verse_id(verse_id):

            return []

        return self._fetch_rows_for_verses((verse_id,))


    def _fetch_rows_for_verses(self, verse_ids):

        if not verse_ids or any(
            not valid_verse_id(verse_id)
            for verse_id in verse_ids
        ):

            return []

        placeholders = ", ".join(
            ["%s"] * len(verse_ids)
        )
        query = ANNOTATION_QUERY.replace(
            "WHERE a.verse_id = %s",
            f"WHERE a.verse_id IN ({placeholders})",
        )

        connection = self.connection_factory()

        try:

            cursor = connection.cursor(
                dictionary=True
            )

            try:

                cursor.execute(
                    query,
                    tuple(verse_ids),
                )

                return cursor.fetchall()

            finally:

                cursor.close()

        finally:

            connection.close()


    def get_annotations(self, verse_id):

        records = []

        for row in self._fetch_rows(verse_id):

            annotation = build_display_annotation(
                row,
                verse_id,
            )

            if annotation is not None:

                records.append(annotation)

        return records


    def get_annotations_for_verses(self, verse_ids):

        ids = tuple(dict.fromkeys(verse_ids))
        records = {verse_id: [] for verse_id in ids}

        for row in self._fetch_rows_for_verses(ids):

            verse_id = row.get("verse_id")

            if verse_id not in records:
                continue

            annotation = build_display_annotation(
                row,
                verse_id,
            )

            if annotation is not None:

                records[verse_id].append(annotation)

        return records


    def lookup(
        self,
        verse_id,
        language,
    ):

        if language not in {"en", "ms"}:

            raise ValueError(
                "Unsupported explanation language."
            )

        records = []

        for row in self._fetch_rows(verse_id):

            evidence = build_annotation_evidence(
                row,
                verse_id,
                language,
            )

            if evidence is not None:

                records.append(evidence)

        return records
