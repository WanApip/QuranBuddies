"""Authorization and serialization of Tajweed annotations."""

import json

from .tajweed_integrity import (
    validate_annotation_integrity,
    valid_text,
)


def approved_flag(value):

    return (
        value is True

        or (
            type(value) is int
            and value == 1
        )
    )


def parse_provenance(value):

    if isinstance(value, dict):
        return value

    if isinstance(value, (str, bytes)):

        try:
            parsed = json.loads(value)

        except (ValueError, TypeError):
            return None

        if isinstance(parsed, dict):
            return parsed

    return None


def provenance_matches(row):

    if type(row.get("provenance_count")) is not int:
        return False

    if row["provenance_count"] != 1:
        return False

    original = parse_provenance(
        row.get("original_record_json")
    )

    if original is None:
        return False

    comparisons = {
        "annotation_id": "annotation_id",

        "verse_id": "verse_id",

        "educational_rule_id": "rule_id",

        "display_utf16_start": "start_offset",

        "display_utf16_end": "end_offset",

        "display_matched_text": "reviewed_phrase",

        "arabic_text_sha256": "verse_text_sha256",

        "arabic_text_edition": "text_edition",

        "arabic_text_version": "text_version",

        "arabic_source_id": "arabic_source_id",
    }

    for original_key, current_key in comparisons.items():

        if original_key not in original:
            return False

        if current_key not in row:
            return False

        expected = original[original_key]
        current = row[current_key]

        if type(expected) is not type(current):
            return False

        if expected != current:
            return False

    if original.get("end_exclusive") is not True:
        return False

    if original.get("start_inclusive") is not True:
        return False

    return True


def authorized_annotation(
    row,
    verse_id,
    *,
    purpose,
):

    if purpose not in {"display", "rag"}:

        raise ValueError(
            "Unsupported authorization purpose."
        )

    if not isinstance(row, dict):
        return False

    integrity = validate_annotation_integrity(
        row,
        expected_verse_id=verse_id,
    )

    if not integrity["valid"]:
        return False

    if row.get("scope") != "Juz 30":
        return False

    for field in [
        "verified",
        "verse_verified",
        "verse_source_verified",
        "rule_verified",
        "source_verified",
        "rule_source_verified",
    ]:

        if not approved_flag(row.get(field)):
            return False

    for field in [
        "content_review_status",
        "verse_review_status",
    ]:

        if row.get(field) != "approved":
            return False

    if not provenance_matches(row):
        return False

    if purpose == "display":

        return approved_flag(
            row.get("approved_for_public_display")
        )

    return approved_flag(
        row.get("approved_for_rag")
    )


def build_display_annotation(
    row,
    verse_id,
):

    if not authorized_annotation(
        row,
        verse_id,
        purpose="display",
    ):

        return None

    return {
        "annotation_id": row["annotation_id"],

        "verse_id": row["verse_id"],

        "rule_id": row["rule_id"],

        "rule_name_en": row.get("rule_name_en"),

        "rule_name_ms": row.get("rule_name_ms"),
        "description_en": row.get("description_en"),
        "description_ms": row.get("description_ms"),
        "note_en": row.get("note_en"),
        "note_ms": row.get("note_ms"),

        "start_offset": row["start_offset"],

        "end_offset": row["end_offset"],

        "offset_unit": "utf16",

        "start_inclusive": True,

        "end_exclusive": True,

        "text_edition": row["text_edition"],

        "text_version": row["text_version"],

        "reviewed_phrase": row["reviewed_phrase"],

        "verse_text_sha256": (
            row["verse_text_sha256"]
        ),

        "source_id": row["source_id"],

        "source_title": row.get("source_title"),

        "source_url": row.get("source_url"),

        "source_attribution": (
            row.get("source_attribution")
        ),

        "verified": True,

        "approved_for_public_display": True,
    }


def build_annotation_evidence(
    row,
    verse_id,
    language,
):

    if language not in {"en", "ms"}:

        raise ValueError(
            "Unsupported explanation language."
        )

    if not authorized_annotation(
        row,
        verse_id,
        purpose="rag",
    ):

        return None

    label = row.get(
        "rule_name_" + language
    )

    if not valid_text(label):
        return None

    note = row.get(
        "note_" + language
    )

    description = row.get(
        "description_" + language
    )

    # A general description must never be
    # represented as an annotation-specific note.

    if valid_text(note):

        explanation = note

        explanation_type = "annotation_note"

        explanation_source_id = row["source_id"]

    elif valid_text(description):

        explanation = description

        explanation_type = "general_rule_description"

        explanation_source_id = row.get(
            "rule_source_id"
        )

        if not valid_text(explanation_source_id):
            return None

        # Keep a single-source citation contract.
        # Cross-source explanation composition is
        # not authorized by this implementation.

        if explanation_source_id != row["source_id"]:
            return None

    else:

        return None

    if language == "en":

        prefix = (
            "Reviewed annotation rule: "
            if explanation_type == "annotation_note"
            else (
                "Reviewed annotation rule: "
            )
        )

        description_label = (
            "Annotation note: "
            if explanation_type == "annotation_note"
            else "General rule description: "
        )

    else:

        prefix = (
            "Hukum anotasi yang disemak: "
        )

        description_label = (
            "Nota anotasi: "
            if explanation_type == "annotation_note"
            else "Penerangan umum hukum: "
        )

    snippet = (
        prefix
        + label.strip()
        + ". "
        + description_label
        + explanation
    )

    return {
        "record_id": row["annotation_id"],

        "category": "tajweed",

        "verse_ids": [verse_id],

        "snippet": snippet,

        "language": language,

        "source_id": explanation_source_id,

        "source_title": row.get("source_title"),

        "source_url": row.get("source_url"),

        "source_attribution": (
            row.get("source_attribution")
        ),

        "verified": True,

        "source_verified": True,

        "approved_for_rag": True,

        "content_review_status": "approved",

        "rule_id": row["rule_id"],

        "explanation_type": explanation_type,
    }
