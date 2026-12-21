"""Live authorization of indexed Quran records.

MySQL is authoritative. ChromaDB membership alone
does not establish current production authorization.
"""

import hashlib

from .evidence_formatter import valid_verse_id

from .ingest_mysql import (
    fetch_mysql_snapshot,
    build_chroma_records,
    _load_database_connection,
)


def valid_arabic_integrity(row):

    if not isinstance(row, dict):
        return False

    verse_id = row.get("verse_id")

    if not valid_verse_id(verse_id):
        return False

    if row.get("scope") != "Juz 30":
        return False

    surah_no, ayah_no = map(
        int, verse_id.split(":")
    )

    if row.get("surah_no") != surah_no:
        return False

    if row.get("ayah_no") != ayah_no:
        return False

    text = row.get("arabic_text")

    expected = row.get("arabic_text_sha256")

    if not isinstance(text, str) or not text.strip():
        return False

    if not isinstance(expected, str):
        return False

    if len(expected) != 64:
        return False

    for field in [
        "arabic_source_id",
        "text_edition",
        "text_version",
    ]:

        value = row.get(field)

        if (
            not isinstance(value, str)
            or not value.strip()
        ):
            return False

    actual = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    return actual == expected.lower()


def build_authorized_quran_records(
    verses,
    translations,
):

    if not isinstance(verses, list):
        raise TypeError("Verses must be a list.")

    if not isinstance(translations, list):
        raise TypeError("Translations must be a list.")

    valid_verses = [
        row for row in verses
        if valid_arabic_integrity(row)
    ]

    parent_ids = {
        row["verse_id"]
        for row in valid_verses
    }

    valid_translations = [
        row for row in translations

        if isinstance(row, dict)

        and row.get("verse_id") in parent_ids

        and row.get("scope") == "Juz 30"

        and row.get("language_code") in {
            "en", "ms"
        }

        and isinstance(row.get("source_id"), str)

        and row["source_id"].strip()
    ]

    records = build_chroma_records(
        valid_verses,
        valid_translations,
    )

    authorized_arabic = {
        record["metadata"]["verse_id"]

        for record in records

        if record["metadata"]["record_type"]
        == "arabic_verse"

        and record["verified_eligible"] is True

        and record["metadata"]["verified"] is True

        and record["metadata"][
            "content_review_status"
        ] == "approved"
    }

    authorized = {}

    for record in records:

        metadata = record["metadata"]

        if record["verified_eligible"] is not True:
            continue

        if metadata.get("verified") is not True:
            continue

        if (
            metadata.get("content_review_status")
            != "approved"
        ):
            continue

        if metadata.get("verse_id") not in authorized_arabic:
            continue

        authorized[record["id"]] = record

    return authorized


def load_authorized_quran_records(
    connection_factory=None,
):

    factory = (
        _load_database_connection
        if connection_factory is None
        else connection_factory
    )

    connection = factory()

    try:

        verses, translations = (
            fetch_mysql_snapshot(connection)
        )

    finally:

        connection.close()

    return build_authorized_quran_records(
        verses,
        translations,
    )


def matches_authorized_record(
    record_id,
    document,
    metadata,
    authorized,
):

    if not isinstance(record_id, str):
        return False

    if not isinstance(document, str):
        return False

    if not isinstance(metadata, dict):
        return False

    current = authorized.get(record_id)

    if current is None:
        return False

    if current.get("verified_eligible") is not True:
        return False

    if metadata.get("verified") is not True:
        return False

    if metadata.get("record_id") != record_id:
        return False

    if metadata.get("content_review_status") != "approved":
        return False

    if document != current["document"]:
        return False

    expected = current["metadata"]

    if set(metadata) != set(expected):
        return False

    for field, value in expected.items():

        observed = metadata[field]

        if type(observed) is not type(value):
            return False

        if observed != value:
            return False

    return True
