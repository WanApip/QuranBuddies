"""Structural integrity checks for QuranBuddies Tajweed annotations.

These checks do not grant religious approval.
All text comparisons preserve the exact stored Unicode content.
"""

import hashlib
import re

from .evidence_formatter import valid_verse_id


def valid_sha256(value):

    return (
        isinstance(value, str)

        and re.fullmatch(
            r"[0-9a-fA-F]{64}",
            value,
        ) is not None
    )


def valid_text(value):

    return (
        isinstance(value, str)
        and bool(value.strip())
    )


def extract_utf16_phrase(text, start, end):

    if not isinstance(text, str):

        raise ValueError(
            "Text must be a string."
        )

    if type(start) is not int:

        raise ValueError(
            "Start offset must be an integer."
        )

    if type(end) is not int:

        raise ValueError(
            "End offset must be an integer."
        )

    try:

        encoded = text.encode("utf-16-le")

    except UnicodeEncodeError as exc:

        raise ValueError(
            "Invalid Unicode text."
        ) from exc

    length = len(encoded) // 2

    if not 0 <= start < end <= length:

        raise ValueError(
            "Invalid UTF-16 offset range."
        )

    try:

        return encoded[
            start * 2:end * 2
        ].decode("utf-16-le")

    except UnicodeDecodeError as exc:

        raise ValueError(
            "Invalid UTF-16 character boundary."
        ) from exc


def validate_annotation_integrity(
    row,
    expected_verse_id=None,
):

    if not isinstance(row, dict):

        return {
            "valid": False,
            "issues": ["invalid_annotation"],
        }

    issues = []

    verse_id = row.get("verse_id")

    if not valid_verse_id(verse_id):

        issues.append(
            "invalid_verse_reference"
        )

    if (
        expected_verse_id is not None
        and verse_id != expected_verse_id
    ):

        issues.append(
            "verse_reference_mismatch"
        )

    for field in [
        "annotation_id",
        "rule_id",
        "source_id",
    ]:

        if not valid_text(row.get(field)):

            issues.append(
                "missing_" + field
            )

    text = row.get("arabic_text")

    verse_hash = row.get(
        "arabic_text_sha256"
    )

    annotation_hash = row.get(
        "verse_text_sha256"
    )

    if not valid_sha256(verse_hash):

        issues.append(
            "invalid_verse_hash"
        )

    if not valid_sha256(annotation_hash):

        issues.append(
            "invalid_annotation_hash"
        )

    if not valid_text(text):

        issues.append(
            "missing_arabic_text"
        )

    else:

        try:

            actual_hash = hashlib.sha256(
                text.encode("utf-8")
            ).hexdigest()

        except UnicodeEncodeError:

            issues.append(
                "invalid_arabic_unicode"
            )

        else:

            if (
                valid_sha256(verse_hash)

                and actual_hash
                != verse_hash.lower()
            ):

                issues.append(
                    "verse_hash_mismatch"
                )

            if (
                valid_sha256(annotation_hash)

                and actual_hash
                != annotation_hash.lower()
            ):

                issues.append(
                    "annotation_hash_mismatch"
                )

    annotation_edition = row.get(
        "text_edition"
    )

    verse_edition = row.get(
        "verse_text_edition"
    )

    if (
        not valid_text(annotation_edition)

        or not valid_text(verse_edition)

        or annotation_edition != verse_edition
    ):

        issues.append(
            "text_edition_mismatch"
        )

    if row.get("offset_unit") != "utf16":

        issues.append(
            "unsupported_offset_unit"
        )

    reviewed_phrase = row.get(
        "reviewed_phrase"
    )

    if not valid_text(reviewed_phrase):

        issues.append(
            "missing_reviewed_phrase"
        )

    if (
        valid_text(text)
        and row.get("offset_unit") == "utf16"
    ):

        try:

            extracted = extract_utf16_phrase(
                text,
                row.get("start_offset"),
                row.get("end_offset"),
            )

        except ValueError:

            issues.append(
                "invalid_utf16_range"
            )

        else:

            if extracted != reviewed_phrase:

                issues.append(
                    "reviewed_phrase_mismatch"
                )

    return {
        "valid": not issues,
        "issues": issues,
    }


def find_overlapping_annotations(records):

    if not isinstance(records, list):

        raise TypeError(
            "Records must be a list."
        )

    overlaps = []

    valid_records = [
        row for row in records

        if isinstance(row, dict)

        and valid_verse_id(
            row.get("verse_id")
        )

        and type(
            row.get("start_offset")
        ) is int

        and type(
            row.get("end_offset")
        ) is int

        and 0 <= row["start_offset"]
        < row["end_offset"]
    ]

    for index, first in enumerate(
        valid_records
    ):

        for second in valid_records[index + 1:]:

            if (
                first["verse_id"]
                != second["verse_id"]
            ):

                continue

            if (
                first["start_offset"]
                < second["end_offset"]

                and second["start_offset"]
                < first["end_offset"]
            ):

                overlaps.append({
                    "verse_id": first["verse_id"],

                    "first_annotation": (
                        first.get("annotation_id")
                    ),

                    "second_annotation": (
                        second.get("annotation_id")
                    ),
                })

    return overlaps
