"""Deterministic checks for generated production responses.

These checks enforce output constraints and reference consistency.
They do not establish factual entailment or religious correctness.
"""

import re
import unicodedata

from .evidence_formatter import valid_verse_id


VALIDATOR_VERSION = "D11.7-v1"

MAX_ANSWER_LENGTH = 4000


REFERENCE_PATTERN = re.compile(
    r"(?<!\d)(\d{1,3})\s*:\s*(\d{1,3})"
    r"(?:\s*[-\u2013\u2014]\s*(\d{1,3}))?"
    r"(?!\d)"
)

URL_PATTERN = re.compile(
    r"(?:https?://|ftp://|www\.|mailto:|javascript:|data:)",
    re.IGNORECASE,
)

HTML_PATTERN = re.compile(
    r"<\s*/?\s*[a-zA-Z][^>]*>"
)

ARABIC_PATTERN = re.compile(
    r"[\u0600-\u06ff"
    r"\u0750-\u077f"
    r"\u0870-\u089f"
    r"\u08a0-\u08ff"
    r"\ufb50-\ufdff"
    r"\ufe70-\ufeff]"
)


def extract_verse_references(answer):

    normalized = unicodedata.normalize(
        "NFKC", answer
    )

    references = set()

    for match in REFERENCE_PATTERN.finditer(
        normalized
    ):

        surah = int(match.group(1))
        start = int(match.group(2))

        end = (
            int(match.group(3))
            if match.group(3)
            else start
        )

        if end < start or end - start > 300:
            raise ValueError(
                "Invalid generated verse range."
            )

        for ayah in range(start, end + 1):

            verse_id = f"{surah}:{ayah}"

            if not valid_verse_id(verse_id):
                raise ValueError(
                    "Invalid or out-of-scope reference."
                )

            references.add(verse_id)

    return references


def validate_production_output(
    answer_obj,
    evidence,
    raw=None,
):

    issues = []

    if not isinstance(answer_obj, dict):
        return ["invalid_answer_object"]

    if isinstance(raw, dict):

        if raw.get("truncated") is True:
            issues.append("truncated_output")

        if (
            "finish_reason" in raw
            and raw["finish_reason"] != "stop"
        ):
            issues.append("invalid_finish_reason")

    if answer_obj.get("status") != "answered":
        return issues

    answer = answer_obj.get("answer")

    if not isinstance(answer, str) or not answer.strip():
        return issues + ["empty_answer"]

    if len(answer) > MAX_ANSWER_LENGTH:
        issues.append("answer_too_long")

    normalized = unicodedata.normalize(
        "NFKC", answer
    )

    if URL_PATTERN.search(normalized):
        issues.append("generated_external_url")

    if HTML_PATTERN.search(normalized):
        issues.append("generated_html")

    if "```" in normalized or "~~~" in normalized:
        issues.append("generated_code_block")

    if ARABIC_PATTERN.search(normalized):
        issues.append("unexpected_arabic_script")

    if any(
        unicodedata.category(char) in {
            "Cc", "Cf"
        }
        and char not in "\n\r\t"

        for char in answer
    ):
        issues.append("invalid_control_character")

    citations = answer_obj.get("citations")

    if (
        not isinstance(citations, list)
        or not all(
            isinstance(item, str)
            for item in citations
        )
    ):
        return issues + ["invalid_citations"]

    cited_sources = set(citations)

    allowed_references = set()

    for row in evidence:

        if not isinstance(row, dict):
            continue

        if row.get("source_id") not in cited_sources:
            continue

        allowed_references.update(
            verse_id
            for verse_id in row.get("verse_ids", [])
            if valid_verse_id(verse_id)
        )

    try:

        generated_references = (
            extract_verse_references(answer)
        )

    except ValueError:

        issues.append("invalid_generated_verse_reference")

    else:

        if not generated_references.issubset(
            allowed_references
        ):

            issues.append(
                "unsupported_generated_verse_reference"
            )

    return list(dict.fromkeys(issues))
