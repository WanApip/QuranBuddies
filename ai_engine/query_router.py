
if __package__:

    from .language_detector import (
        LanguageDetector,
        get_unsupported_message,
        get_clarification_message
    )

    from .verse_parser import VerseParser
    from .intent_classifier import IntentClassifier

else:

    from language_detector import (
        LanguageDetector,
        get_unsupported_message,
        get_clarification_message
    )

    from verse_parser import VerseParser
    from intent_classifier import IntentClassifier


import re


class QueryRouter:

    def __init__(self, *, production=False):

        self.production = production

        if production:
            from .emotion_classifier import EmotionClassifier
            self.emotion_classifier = EmotionClassifier()

        self.language_detector = LanguageDetector()

        if self.production:

            self.language_detector.ENGLISH_MARKERS = (
                self.language_detector.ENGLISH_MARKERS
                | {
                    "translate",
                    "translation",
                    "translations",
                    "read",
                    "english",
                }
            )

            self.language_detector.MALAY_MARKERS = (
                self.language_detector.MALAY_MARKERS
                | {
                    "terjemah",
                    "terjemahan",
                    "terjemahkan",
                    "baca",
                    "melayu",
                }
            )

        self.verse_parser = VerseParser()

        self.intent_classifier = IntentClassifier()

    @staticmethod
    def clarification_message(reason, language):

        messages = {

            "missing_translation_reference": {
                "en": "Which Surah and verse would you like translated?",
                "ms": "Surah dan ayat manakah yang ingin diterjemahkan?"
            },

            "ambiguous_emotion": {
                "en": (
                    "You mentioned more than one emotion. "
                    "Which feeling would you like verse recommendations for?"
                ),
                "ms": (
                    "Anda menyatakan lebih daripada satu emosi. "
                    "Emosi manakah yang ingin diberikan cadangan ayat?"
                )
            },

            "unknown_emotion": {
                "en": (
                    "Could you describe the feeling you want help with? "
                    "I support sadness, fear, worry and happiness."
                ),
                "ms": (
                    "Bolehkah anda nyatakan perasaan anda? "
                    "Saya menyokong emosi sedih, takut, risau dan gembira."
                )
            },

            "unsupported_emotion": {
                "en": (
                    "This emotion is outside my current recommendation categories. "
                    "I support sadness, fear, worry and happiness."
                ),
                "ms": (
                    "Emosi ini di luar kategori cadangan semasa. "
                    "Saya menyokong emosi sedih, takut, risau dan gembira."
                )
            },

            "missing_surah": {
                "en": "Which Surah are you referring to?",
                "ms": "Surah manakah yang anda maksudkan?"
            },

            "missing_ayah": {
                "en": "Which verse would you like to learn?",
                "ms": "Ayat manakah yang ingin anda pelajari?"
            },

            "unrecognised_surah": {
                "en": "Please confirm the Surah name.",
                "ms": "Sila sahkan nama Surah."
            },

            "multiple_references": {
                "en": "Please specify one verse at a time.",
                "ms": "Sila nyatakan satu ayat pada satu masa."
            },

            "conflicting_reference": {
                "en": "Please confirm the correct Surah and verse.",
                "ms": "Sila sahkan Surah dan ayat yang betul."
            },

            "multiple_intents": {
                "en": (
                    "Would you like to learn Tajweed, "
                    "explore a Quranic story, or receive "
                    "verse recommendations?"
                ),
                "ms": (
                    "Adakah anda ingin belajar Tajwid, "
                    "mengetahui kisah al-Quran, atau "
                    "mendapatkan cadangan ayat?"
                )
            },

            "missing_feature_or_ayah": {
                "en": (
                    "What would you like to learn "
                    "about this Surah?"
                ),
                "ms": (
                    "Apakah yang ingin anda pelajari "
                    "tentang Surah ini?"
                )
            }
        }

        selected = messages.get(reason)

        if selected is None:
            return get_clarification_message()

        if language in {"en", "ms"}:
            return selected[language]

        return selected["en"] + "\n" + selected["ms"]

    def route(
        self,
        message,
        previous_language=None
    ):

        if not isinstance(message, str):

            raise TypeError(
                "Message must be a string."
            )

        language = self.language_detector.detect(
            message,
            previous_language=previous_language
        )

        emotion = None

        if self.production:
            emotion = self.emotion_classifier.classify(message)

            from .routing_safety import possible_serious_distress

            if (
                emotion["status"] == "safety_review"
                or possible_serious_distress(message)
            ):

                answers = {
                    "en": (
                        "I'm sorry you may be going through something difficult. "
                        "Your safety matters. If you might hurt yourself or are "
                        "in immediate danger, contact local emergency services "
                        "or go to the nearest emergency department. "
                        "Please reach out to someone you trust who can stay with you. "
                        "Are you safe right now?"
                    ),
                    "ms": (
                        "Saya simpati dengan kesukaran yang mungkin anda alami. "
                        "Keselamatan anda penting. Jika anda mungkin mencederakan "
                        "diri atau berada dalam bahaya segera, hubungi perkhidmatan "
                        "kecemasan tempatan atau pergi ke jabatan kecemasan terdekat. "
                        "Hubungi seseorang yang dipercayai untuk menemani anda. "
                        "Adakah anda selamat sekarang?"
                    ),
                }

                lang = language["detected_language"]

                return {
                    "detected_language": lang,
                    "intent": "safety_review",
                    "category": None,
                    "route": "safety_review",
                    "reference": {"status": "not_checked"},
                    "reason": "possible_serious_distress",
                    "answer": answers.get(lang) or (
                        answers["en"] + "\n" + answers["ms"]
                    ),
                    "language_diagnostics": language,
                    "matched_terms": [],
                    "emotion_id": None,
                }

        reference = self.verse_parser.parse(
            message
        )

        classification = (
            self.intent_classifier.classify(
                message,
                reference,
                production=self.production,
            )
        )

        detected_language = language[
            "detected_language"
        ]

        intent = classification["intent"]

        reason = classification["reason"]

        result = {
            "detected_language": detected_language,
            "intent": intent,
            "category": classification["category"],
            "route": None,
            "reference": reference,
            "reason": reason,
            "answer": None,
            "language_diagnostics": language,
            "matched_terms": (
                classification["matched_terms"]
            )
        }

        # Step 1: Empty or invalid input.
        if (
            language["status"] == "invalid"
            or intent == "invalid"
        ):

            result["route"] = "invalid"

            result["answer"] = (
                "Please enter a question. / "
                "Sila masukkan soalan."
            )

            return result

        # Step 2: Unsupported requests must
        # never proceed to retrieval.
        if intent == "unsupported":

            result["route"] = "abstain"

            if detected_language in {"en", "ms"}:

                result["answer"] = (
                    get_unsupported_message(
                        detected_language
                    )
                )

            else:

                result["answer"] = (
                    get_unsupported_message("en")
                    + "\n"
                    + get_unsupported_message("ms")
                )

            return result

        # Step 3: Missing or conflicting details.
        if intent == "clarification":

            result["route"] = "clarification"

            result["answer"] = (
                self.clarification_message(
                    reason,
                    detected_language
                )
            )

            return result

        # Step 4: Resolve language before
        # processing a supported request.
        if detected_language is None:

            result["route"] = "clarification"

            result["reason"] = "unresolved_language"

            result["answer"] = (
                get_clarification_message()
            )

            return result

        if self.production and intent == "emotion":

            status = emotion["status"]

            if status != "classified":

                reasons = {
                    "ambiguous": "ambiguous_emotion",
                    "unsupported": "unsupported_emotion",
                }

                reason = reasons.get(
                    status,
                    "unknown_emotion",
                )

                result["route"] = "clarification"
                result["reason"] = reason
                result["emotion_id"] = None

                result["answer"] = self.clarification_message(
                    reason,
                    detected_language,
                )

                return result

            result["emotion_id"] = emotion["emotion_id"]

        if self.production and intent == "translation":

            from .routing_safety import translation_target

            target = translation_target(
                message,
                detected_language,
            )

            if target["status"] != "resolved":

                result["route"] = "clarification"

                result["reason"] = (
                    "multiple_translation_languages"
                    if target["status"] == "multiple"
                    else "unsupported_translation_language"
                )

                result["answer"] = (
                    "Please choose one supported translation language: English or Malay."
                    if detected_language == "en"
                    else "Sila pilih satu bahasa terjemahan yang disokong: Inggeris atau Melayu."
                )

                return result

            result["translation_language"] = target["language"]

        # Step 5: Exact verse lookup.
        if reference["status"] == "valid":

            result["route"] = "exact_verse"

            return result

        # Step 6: Semantic retrieval.
        if intent in {
            "tajweed_general",
            "story",
            "emotion"
        }:

            result["route"] = "semantic"

            return result

        # Final fallback: fail closed.
        result["route"] = "abstain"

        result["reason"] = "no_valid_route"

        result["answer"] = (
            get_unsupported_message(
                detected_language
            )
        )

        return result
