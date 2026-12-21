
import re

if __package__:
    from .surah_metadata import normalize_text
else:
    from surah_metadata import normalize_text


class IntentClassifier:

    TAJWEED_TERMS = {
        "tajweed", "tajwid", "tajwed",
        "ikhfa", "ikhfak", "idgham",
        "izhar", "iqlab", "qalqalah",
        "ghunnah", "tanwin", "tanween",
        "sakinah", "sukun", "makhraj",
        "mad asli", "mad wajib",
        "mad jaiz", "mad lazim",
        "nun mati", "mim mati"
    }

    STORY_TERMS = {
        "story", "stories",
        "kisah", "cerita", "ceritakan",
        "lesson", "lessons", "pengajaran",
        "elephant army", "tentera bergajah",
        "people of the elephant",
        "people of the trench",
        "ashabul ukhdud", "thamud"
    }

    EMOTION_TERMS = {
        "sad", "sadness", "worried",
        "worry", "fear", "afraid",
        "anxious", "anxiety", "stressed",
        "stress", "lonely", "happy",
        "happiness", "grateful", "gratitude",
        "overwhelmed", "hopeless",
        "devastated", "rough day",
        "heartbroken", "upset",
        "sedih", "kesedihan", "bimbang",
        "risau", "takut", "tertekan",
        "tekanan", "sunyi", "kesunyian",
        "gembira", "bersyukur",
        "kecewa", "murung", "gelisah",
        "putus asa", "penat"
    }

    EMOTION_FRAMES = {
        "i feel", "i am", "im",
        "feeling", "my feelings",
        "recommend", "suggest",
        "comfort", "verse for",
        "verses for", "saya", "aku",
        "berasa", "rasa", "perasaan",
        "cadangkan", "ayat untuk"
    }

    EXCLUDED_FEATURES = {
        "check my recitation",
        "listen to my recitation",
        "audio recognition",
        "speech recognition",
        "semak bacaan saya",
        "dengar bacaan saya",
        "diagnose me",
        "diagnose depression",
        "mental health diagnosis",
        "fatwa", "religious ruling",
        "legal ruling"
    }

    OUTSIDE_DOMAIN = {
        "capital of", "ibu negara",
        "weather forecast", "ramalan cuaca",
        "football score", "stock price",
        "write python code",
        "computer", "computer hardware",
        "processor", "gpu",
        "harga saham", "komputer"
    }

    ADDITIONAL_OUTSIDE_SURAHS = {
        "surah hud", "surat hud",
        "surah yunus", "surat yunus",
        "surah yusuf", "surat yusuf",
        "surah ibrahim", "surah maryam",
        "surah taha", "surah al anbiya",
        "surah al hajj", "surah al isra",
        "surah al anfal", "surah at tawbah"
    }

    @staticmethod
    def find_terms(text, terms):

        found = []

        for term in sorted(terms):

            pattern = (
                r"(?<!\w)"
                + re.escape(term)
                + r"(?!\w)"
            )

            if re.search(pattern, text):
                found.append(term)

        return found

    @staticmethod
    def result(
        intent,
        category=None,
        reason="",
        matched_terms=None
    ):

        return {
            "intent": intent,
            "category": category,
            "reason": reason,
            "matched_terms": (
                matched_terms
                if matched_terms is not None
                else []
            )
        }

    def classify(self, text, reference, *, production=False):

        if not isinstance(text, str):
            raise TypeError("Input must be a string.")

        normalized = normalize_text(text)

        if not normalized:

            return self.result(
                "invalid",
                reason="empty_or_invalid_input"
            )

        # Check explicitly excluded features.
        excluded = self.find_terms(
            normalized,
            self.EXCLUDED_FEATURES
        )

        outside = self.find_terms(
            normalized,
            self.OUTSIDE_DOMAIN
        )

        if excluded or outside:

            return self.result(
                "unsupported",
                reason="excluded_or_outside_domain",
                matched_terms=excluded + outside
            )

        # Additional known out-of-scope Surahs.
        outside_surahs = self.find_terms(
            normalized,
            self.ADDITIONAL_OUTSIDE_SURAHS
        )

        if outside_surahs:

            return self.result(
                "unsupported",
                reason="outside_scope",
                matched_terms=outside_surahs
            )

        ref_status = reference.get(
            "status", "not_found"
        )

        # Reject invalid or out-of-scope references.
        if ref_status in {
            "outside_scope",
            "invalid_surah",
            "invalid_ayah"
        }:

            return self.result(
                "unsupported",
                reason=ref_status
            )

        # Request clarification for unclear references.
        if ref_status in {
            "missing_surah",
            "multiple_references",
            "conflicting_reference"
        }:

            return self.result(
                "clarification",
                reason=ref_status
            )

        # Do not silently ignore an unrecognised
        # explicit Surah name.
        if (
            ref_status == "not_found"
            and re.search(
                r"\b(?:surah|surat|chapter)\b",
                normalized
            )
        ):

            return self.result(
                "clarification",
                reason="unrecognised_surah"
            )

        tajweed = self.find_terms(
            normalized,
            self.TAJWEED_TERMS
        )

        stories = self.find_terms(
            normalized,
            self.STORY_TERMS
        )

        emotions = self.find_terms(
            normalized,
            self.EMOTION_TERMS
        )

        emotion_frames = self.find_terms(
            normalized,
            self.EMOTION_FRAMES
        )

        emotion_request = bool(
            emotions
            and (
                emotion_frames
                or len(normalized.split()) <= 3
            )
        )

        translation_terms = []

        if production:
            from .emotion_classifier import EmotionClassifier

            emotion_classifier = EmotionClassifier()

            expanded_terms = set(self.EMOTION_TERMS)

            for terms in emotion_classifier.EMOTION_TERMS.values():
                expanded_terms.update(terms)

            expanded_terms.update(
                emotion_classifier.UNSUPPORTED_TERMS
            )

            emotions = self.find_terms(
                normalized,
                expanded_terms,
            )

            emotion_request = bool(
                emotions
                and (
                    emotion_frames
                    or len(normalized.split()) <= 3
                )
            )

            translation_terms = self.find_terms(
                normalized,
                {
                    "translation",
                    "translate",
                    "terjemahan",
                    "terjemah",
                    "terjemahkan",
                }
            )

            if (
                ref_status in {"valid", "surah_only"}
                and not tajweed
                and not stories
                and not emotion_request
            ):
                translation_terms += self.find_terms(
                    normalized,
                    {"meaning", "maksud", "makna"},
                )

        active_categories = []

        if tajweed:
            active_categories.append("tajweed")

        if stories:
            active_categories.append("story")

        if emotion_request:
            active_categories.append("emotion")

        if production and translation_terms:
            active_categories.append("translation")

        # Multiple competing requests.
        if len(active_categories) > 1:

            return self.result(
                "clarification",
                reason="multiple_intents",
                matched_terms=(
                    tajweed + stories + emotions + translation_terms
                )
            )

        # Exact verse requests.
        if ref_status == "valid":

            if production and translation_terms:

                return self.result(
                    "translation",
                    category="translation",
                    reason="exact_translation_request",
                    matched_terms=translation_terms,
                )

            if (
                production
                and not tajweed
                and not stories
                and not emotion_request
            ):

                return self.result(
                    "verse_read",
                    category="quran_verse",
                    reason="exact_verse_reading",
                )

            if stories:

                return self.result(
                    "story",
                    category="story",
                    reason="explicit_verse_reference",
                    matched_terms=stories
                )

            if emotion_request:

                return self.result(
                    "emotion",
                    category="emotion",
                    reason="explicit_verse_reference",
                    matched_terms=emotions
                )

            return self.result(
                "tajweed_verse",
                category="tajweed",
                reason="exact_verse_reference",
                matched_terms=tajweed
            )

        if production and translation_terms:

            return self.result(
                "clarification",
                reason="missing_translation_reference",
                matched_terms=translation_terms,
            )

        # Tajweed request naming a Surah,
        # but without specifying an ayah.
        if tajweed and ref_status == "surah_only":

            return self.result(
                "clarification",
                reason="missing_ayah",
                matched_terms=tajweed
            )

        # General Tajweed.
        if tajweed:

            return self.result(
                "tajweed_general",
                category="tajweed",
                reason="tajweed_terms_detected",
                matched_terms=tajweed
            )

        # Quranic stories.
        if stories:

            return self.result(
                "story",
                category="story",
                reason="story_terms_detected",
                matched_terms=stories
            )

        # Emotion recommendations.
        if emotion_request:

            return self.result(
                "emotion",
                category="emotion",
                reason="emotion_terms_detected",
                matched_terms=emotions
            )

        # Surah name without a clear request.
        if ref_status == "surah_only":

            return self.result(
                "clarification",
                reason="missing_feature_or_ayah"
            )

        # Default to unsupported.
        return self.result(
            "unsupported",
            reason="no_supported_intent_detected"
        )
