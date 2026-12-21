"""Conservative bilingual emotion classification for QuranBuddies."""

from __future__ import annotations

import re
import unicodedata

from .emotion_metadata import SUPPORTED_EMOTIONS


class EmotionClassifier:

    EMOTION_TERMS = {
        "sadness": {
            "sad", "sadness", "unhappy",
            "heartbroken", "lonely", "loneliness",
            "devastated", "disappointed",
            "grief", "grieving",
            "sedih", "kesedihan", "kecewa",
            "sunyi", "kesunyian", "bersedih",
            "dukacita", "patah hati",
            "murung",
        },

        "fear": {
            "fear", "fearful", "afraid",
            "scared", "frightened", "terrified",
            "panic", "panicking",
            "takut", "ketakutan", "gerun",
            "panik",
        },

        "worry": {
            "worry", "worried", "worrying",
            "anxious", "anxiety",
            "stress", "stressed",
            "nervous", "overwhelmed",
            "risau", "bimbang", "kebimbangan",
            "gelisah", "cemas", "tertekan",
            "tekanan", "kerisauan",
        },

        "happiness": {
            "happy", "happiness", "joy",
            "joyful", "grateful", "gratitude",
            "thankful", "delighted",
            "gembira", "kegembiraan",
            "bahagia", "kebahagiaan",
            "bersyukur", "kesyukuran",
            "syukur", "seronok",
        },
    }

    NEGATION_TERMS = {
        "not", "never", "no", "without",
        "dont", "don t", "do not",
        "isnt", "isn t",
        "wasnt", "wasn t",
        "tidak", "tak", "bukan",
        "tiada", "jangan", "tanpa",
    }

    CLAUSE_BOUNDARIES = {
        "but", "however", "yet", "although",
        "tetapi", "tapi", "namun",
        "walaupun",
    }

    UNSUPPORTED_TERMS = {
        "angry", "anger", "furious",
        "jealous", "jealousy",
        "disgust", "disgusted",
        "bored", "boredom",
        "marah", "kemarahan",
        "cemburu", "iri hati",
        "jijik", "bosan",
    }

    DISTRESS_TERMS = {
        "suicide", "suicidal",
        "kill myself", "end my life",
        "hurt myself", "self harm",
        "want to die", "wish i was dead",
        "bunuh diri", "membunuh diri",
        "cederakan diri", "nak mati",
        "mahu mati", "ingin mati",
        "tak mahu hidup",
        "tidak mahu hidup",
    }

    @staticmethod
    def normalize(text):

        text = unicodedata.normalize(
            "NFKC", text
        ).casefold()

        text = re.sub(
            r"['\u2019]", " ", text
        )

        text = re.sub(
            r"[^\w\s]",
            " ; ",
            text,
            flags=re.UNICODE,
        )

        return " ".join(text.split())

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

    def is_negated(self, prefix):

        tokens = prefix.split()

        recent = []

        for token in reversed(tokens):

            if (
                token == ";"
                or token in self.CLAUSE_BOUNDARIES
            ):
                break

            recent.append(token)

            if len(recent) >= 4:
                break

        window = " ".join(
            reversed(recent)
        )

        return bool(
            self.find_terms(
                window,
                self.NEGATION_TERMS,
            )
        )

    @staticmethod
    def result(
        status,
        emotion_id=None,
        matched_terms=None,
        negated_terms=None,
        candidates=None,
        reason="",
    ):

        return {
            "status": status,
            "emotion_id": emotion_id,
            "matched_terms": matched_terms or [],
            "negated_terms": negated_terms or [],
            "candidates": candidates or [],
            "reason": reason,
            "method": "bilingual_rule_based",
        }

    def classify(self, text):

        if not isinstance(text, str):
            raise TypeError(
                "Input must be a string."
            )

        normalized = self.normalize(text)

        if not normalized.strip(" ;"):

            return self.result(
                "invalid",
                reason="empty_input",
            )

        distress = self.find_terms(
            normalized,
            self.DISTRESS_TERMS,
        )

        if distress:

            return self.result(
                "safety_review",
                matched_terms=distress,
                reason="possible_serious_distress",
            )

        unsupported = self.find_terms(
            normalized,
            self.UNSUPPORTED_TERMS,
        )

        matches = {}
        negated = []

        for emotion_id, terms in (
            self.EMOTION_TERMS.items()
        ):

            positive_terms = set()

            for term in sorted(terms):

                pattern = (
                    r"(?<!\w)"
                    + re.escape(term)
                    + r"(?!\w)"
                )

                for match in re.finditer(
                    pattern,
                    normalized,
                ):

                    prefix = normalized[
                        :match.start()
                    ]

                    if self.is_negated(prefix):

                        negated.append(term)

                    else:

                        positive_terms.add(term)

            if positive_terms:

                matches[emotion_id] = sorted(
                    positive_terms
                )

        candidates = sorted(matches)

        matched_terms = sorted({
            term
            for terms in matches.values()
            for term in terms
        })

        negated = sorted(set(negated))

        if unsupported:

            return self.result(
                "unsupported",
                matched_terms=sorted(
                    set(matched_terms + unsupported)
                ),
                negated_terms=negated,
                candidates=candidates,
                reason="unsupported_emotion_present",
            )

        if len(candidates) > 1:

            return self.result(
                "ambiguous",
                matched_terms=matched_terms,
                negated_terms=negated,
                candidates=candidates,
                reason="multiple_emotions_detected",
            )

        if len(candidates) == 1:

            emotion_id = candidates[0]

            if emotion_id not in SUPPORTED_EMOTIONS:

                raise RuntimeError(
                    "Unsupported classifier mapping."
                )

            return self.result(
                "classified",
                emotion_id=emotion_id,
                matched_terms=matched_terms,
                negated_terms=negated,
                candidates=candidates,
                reason="single_supported_emotion",
            )

        return self.result(
            "unknown",
            negated_terms=negated,
            reason=(
                "only_negated_emotions"
                if negated
                else "no_supported_emotion_detected"
            ),
        )
