"""Additional bilingual routing safeguards."""

import re
import unicodedata


DISTRESS_PHRASES = (
    r"\bself\s+harm\b",
    r"\bsuicidal\b",
    r"\bsuicide\b",
    r"\bkill myself\b",
    r"\bhurt myself\b",
    r"\bend my life\b",
    r"\btake my own life\b",
    r"\bwant to die\b",
    r"\bdon't want to live\b",
    r"\bdo not want to live\b",
    r"\bbunuh diri\b",
    r"\bmencederakan diri\b",
    r"\bcederakan diri\b",
    r"\bmenyakiti diri\b",
    r"\bmahu mati\b",
    r"\bnak mati\b",
    r"\btidak mahu hidup\b",
    r"\btak nak hidup\b",
    r"\bmengakhiri hidup\b",
)


def normalize_text(message):

    text = unicodedata.normalize(
        "NFKC", message
    ).casefold()

    text = text.replace("\u2019", "'")

    text = re.sub(
        r"[-\u2010-\u2015\u2212]",
        " ",
        text,
    )

    return re.sub(r"\s+", " ", text).strip()


def possible_serious_distress(message):

    if not isinstance(message, str):
        return False

    text = normalize_text(message)

    return any(
        re.search(pattern, text)
        for pattern in DISTRESS_PHRASES
    )


LANGUAGE_ALIASES = {
    "english": "en",
    "inggeris": "en",
    "malay": "ms",
    "melayu": "ms",
}

LANGUAGE_PATTERN = (
    r"(?:bahasa\s+)?"
    r"(english|inggeris|malay|melayu)"
)

UNSUPPORTED_LANGUAGES = (
    r"arabic|arab|chinese|mandarin|cina|"
    r"french|perancis|japanese|jepun|"
    r"korean|korea|tamil|hindi|urdu|"
    r"spanish|german|russian|thai|"
    r"indonesian|indonesia|turkish|"
    r"portuguese|italian|vietnamese"
)


def translation_target(message, default_language):

    text = normalize_text(message)

    targets = set()

    for match in re.finditer(
        r"\b(?:into|in|to|dalam|ke)\s+"
        r"(?:both\s+|kedua-dua\s+)?"
        + LANGUAGE_PATTERN
        + r"\b",
        text,
    ):
        targets.add(
            LANGUAGE_ALIASES[match.group(1)]
        )

    for match in re.finditer(
        LANGUAGE_PATTERN
        + r"\s*(?:and|or|dan|atau|&|/|,)\s*"
        + LANGUAGE_PATTERN
        + r"\b",
        text,
    ):
        targets.add(
            LANGUAGE_ALIASES[match.group(1)]
        )
        targets.add(
            LANGUAGE_ALIASES[match.group(2)]
        )

    unsupported = re.search(
        r"\b(?:into|in|to|dalam|ke)\s+"
        r"(?:bahasa\s+)?(?:"
        + UNSUPPORTED_LANGUAGES
        + r")\b",
        text,
    )

    mixed_unsupported = re.search(
        LANGUAGE_PATTERN
        + r"\s*(?:and|or|dan|atau|&|/|,)\s*"
        + r"(?:bahasa\s+)?(?:"
        + UNSUPPORTED_LANGUAGES
        + r")\b",
        text,
    )

    if unsupported or mixed_unsupported:
        return {
            "status": "unsupported",
            "language": None,
        }

    if len(targets) > 1:
        return {
            "status": "multiple",
            "language": None,
        }

    return {
        "status": "resolved",
        "language": (
            next(iter(targets))
            if targets
            else default_language
        ),
    }
