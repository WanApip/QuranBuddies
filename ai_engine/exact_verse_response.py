"""Deterministic responses using authorized Quran database content."""

from .evidence_formatter import valid_verse_id
from .prompt_builder import fallback


SUPPORTED_INTENTS = {"translation", "verse_read"}


def valid_text(value):
    return isinstance(value, str) and bool(value.strip())


def source_details(source_id, title=None, url=None, attribution=None):

    if not valid_text(source_id):
        return None

    return {
        "source_id": source_id,
        "source_title": title,
        "source_url": url,
        "source_attribution": attribution,
    }


def build_exact_response(
    verse,
    verse_id,
    intent,
    language,
    translation_language=None,
):

    if language not in {"en", "ms"}:
        raise ValueError("Unsupported response language.")

    if intent not in SUPPORTED_INTENTS:
        raise ValueError("Unsupported exact verse intent.")

    if not valid_verse_id(verse_id):
        raise ValueError("Invalid Juz 30 verse reference.")

    failed = {
        "answer": fallback(language),
        "evidence": [],
        "verses": [],
    }

    if not isinstance(verse, dict):
        return failed

    if verse.get("verse_id") != verse_id:
        return failed

    if verse.get("verified") is not True:
        return failed

    if verse.get("source_verified") is not True:
        return failed

    if verse.get("content_review_status") != "approved":
        return failed

    arabic = verse.get("arabic_text")

    if not valid_text(arabic):
        return failed

    source = verse.get("source")

    if not isinstance(source, dict):
        return failed

    arabic_source = source_details(
        source.get("source_id"),
        source.get("title"),
        source.get("url"),
        source.get("attribution"),
    )

    if arabic_source is None:
        return failed

    evidence = [arabic_source]

    public_verse = {
        "verse_id": verse_id,
        "surah_no": int(verse_id.split(":")[0]),
        "ayah_no": int(verse_id.split(":")[1]),
        "arabic_text": arabic,
        "arabic_text_sha256": verse.get("arabic_text_sha256"),
        "text_edition": verse.get("text_edition"),
        "text_version": verse.get("text_version"),
        "source": dict(source),
        "verified": True,
        "source_verified": True,
        "content_review_status": "approved",
        "translation_en": None,
        "translation_ms": None,
        "translations": {},
    }

    if intent == "verse_read":

        heading = (
            f"Ayat al-Quran {verse_id}"
            if language == "ms"
            else f"Quran verse {verse_id}"
        )

        answer = heading + "\n\n" + arabic

    else:

        target = translation_language or language

        if target not in {"en", "ms"}:
            return failed

        translations = verse.get("translations")

        if not isinstance(translations, dict):
            return failed

        translation = translations.get(target)

        if not isinstance(translation, dict):
            return failed

        if translation.get("language_code") != target:
            return failed

        if translation.get("verified") not in (True, 1):
            return failed

        if translation.get("source_verified") not in (True, 1):
            return failed

        if translation.get("content_review_status") != "approved":
            return failed

        text = translation.get("translation_text")

        if not valid_text(text):
            return failed

        translation_source = source_details(
            translation.get("source_id"),
            translation.get("source_title"),
            translation.get("source_url"),
            translation.get("source_attribution"),
        )

        if translation_source is None:
            return failed

        evidence.append(translation_source)

        public_verse[f"translation_{target}"] = text

        public_verse["translations"][target] = dict(
            translation
        )

        if language == "ms":
            heading = f"Terjemahan ayat {verse_id}"
            label = "Bahasa Melayu" if target == "ms" else "Bahasa Inggeris"
            translator_label = "Penterjemah"
        else:
            heading = f"Translation of verse {verse_id}"
            label = "Malay" if target == "ms" else "English"
            translator_label = "Translator"

        answer = (
            heading
            + f" ({label})"
            + "\n\n"
            + arabic
            + "\n\n"
            + text
        )

        translator = translation.get("translator")

        if valid_text(translator):
            answer += f"\n\n{translator_label}: {translator}"

    for row in evidence:

        row["verse_ids"] = [verse_id]

    citations = list(dict.fromkeys(
        row["source_id"] for row in evidence
    ))

    return {
        "answer": {
            "status": "answered",
            "answer": answer,
            "citations": citations,
        },
        "evidence": evidence,
        "verses": [public_verse],
    }
