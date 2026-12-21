"""Conservative contextual filtering for emotion recommendations.

This module determines contextual eligibility only.
It does not authorize religious evidence or assess mental health.
"""

from __future__ import annotations

from .emotion_classifier import EmotionClassifier
from .emotion_metadata import SUPPORTED_EMOTIONS


POLICY_VERSION = "B2-v1"


CONTEXT_TERMS = {
    "protection": {
        "protection",
        "protect me",
        "seeking refuge",
        "perlindungan",
        "memohon perlindungan",
    },

    "whispering": {
        "whisperer",
        "whispering",
        "waswas",
        "bisikan",
        "pembisik",
    },

    "historical_provision": {
        "quraysh",
        "quraish",
        "quraisy",
    },

    "religious_reflection": {
        "reverential fear",
        "religious accountability",
        "accountability before allah",
        "standing before my lord",
        "fear of allah",
        "takut kepada allah",
        "takut akan allah",
        "pertanggungjawaban di hadapan allah",
        "peringatan ilahi",
    },

    "spiritual_peace": {
        "spiritual peace",
        "tranquil soul",
        "spiritual tranquility",
        "kedamaian rohani",
        "ketenangan rohani",
        "jiwa yang tenang",
    },

    "worship": {
        "worship",
        "remembrance",
        "dhikr",
        "zikir",
        "ibadah",
        "mengingati allah",
    },

    "decision_making": {
        "decision",
        "decisions",
        "choice",
        "choices",
        "what to do",
        "how to act",
        "pilihan",
        "keputusan",
        "tindakan yang patut",
    },

    "sacred_time": {
        "night of decree",
        "laylat al qadr",
        "laylatul qadr",
        "lailatul qadar",
        "malam al qadar",
        "malam lailatulqadar",
    },

    "generosity": {
        "generosity",
        "charity",
        "giving",
        "donation",
        "sedekah",
        "bersedekah",
        "sumbangan",
        "kemurahan hati",
    },

    "spiritual_growth": {
        "spiritual growth",
        "purification",
        "spiritual success",
        "perkembangan rohani",
        "penyucian diri",
        "kejayaan rohani",
    },
}


DISTRESS_CONTEXT_TERMS = {
    "panic",
    "panicking",
    "panic attack",
    "anxiety",
    "anxious",
    "terrified",
    "overwhelmed",
    "panik",
    "serangan panik",
    "cemas",
    "gelisah",
}


# Explicit mapping policies based on Phase 5 dataset caveats.
# None means no extra contextual restriction in this policy.

MAPPING_POLICY = {
    "EMO-FEA-001": ("fear", None),
    "EMO-FEA-002": ("fear", "whispering"),
    "EMO-FEA-003": ("fear", "historical_provision"),
    "EMO-FEA-004": ("fear", "religious_reflection"),
    "EMO-FEA-005": ("fear", "religious_reflection"),
    "EMO-FEA-006": ("fear", "religious_reflection"),

    "EMO-HAP-001": ("happiness", None),
    "EMO-HAP-002": ("happiness", None),
    "EMO-HAP-003": ("happiness", None),
    "EMO-HAP-004": ("happiness", "sacred_time"),
    "EMO-HAP-005": ("happiness", "generosity"),
    "EMO-HAP-006": ("happiness", "spiritual_growth"),

    "EMO-SAD-001": ("sadness", None),
    "EMO-SAD-002": ("sadness", None),
    "EMO-SAD-003": ("sadness", None),
    "EMO-SAD-004": ("sadness", None),
    "EMO-SAD-005": ("sadness", "spiritual_peace"),
    "EMO-SAD-006": ("sadness", "worship"),

    "EMO-WOR-001": ("worry", None),
    "EMO-WOR-002": ("worry", None),
    "EMO-WOR-003": ("worry", "decision_making"),
    "EMO-WOR-004": ("worry", "historical_provision"),
    "EMO-WOR-005": ("worry", None),
    "EMO-WOR-006": ("worry", "spiritual_peace"),
}


def detect_context(question):

    if not isinstance(question, str):
        raise TypeError("Question must be a string.")

    classifier = EmotionClassifier()

    normalized = classifier.normalize(question)

    contexts = set()

    for context_id, terms in CONTEXT_TERMS.items():

        for term in terms:

            normalized_term = classifier.normalize(term)

            import re

            pattern = (
                r"(?<!\w)"
                + re.escape(normalized_term)
                + r"(?!\w)"
            )

            for match in re.finditer(pattern, normalized):

                prefix = normalized[:match.start()]

                if not classifier.is_negated(prefix):
                    contexts.add(context_id)

    distress = bool(
        classifier.find_terms(
            normalized,
            DISTRESS_CONTEXT_TERMS,
        )
    )

    # A distress-related expression prevents the automatic
    # selection of religious accountability or tranquil-soul
    # passages even when relevant keywords are also present.

    if distress:
        contexts.discard("religious_reflection")
        contexts.discard("spiritual_peace")
        contexts.discard("spiritual_growth")
        contexts.discard("whispering")

    return {
        "contexts": sorted(contexts),
        "distress_context": distress,
        "policy_version": POLICY_VERSION,
    }


def filter_contextual_evidence(
    question,
    emotion_id,
    records,
    *,
    policy=None,
):

    if emotion_id not in SUPPORTED_EMOTIONS:
        raise ValueError("Unsupported emotion ID.")

    if not isinstance(records, list):
        raise TypeError("Records must be a list.")

    active_policy = MAPPING_POLICY if policy is None else policy

    context = detect_context(question)

    contexts = set(context["contexts"])

    selected = []
    rejected = []

    for row in records:

        if not isinstance(row, dict):

            rejected.append({
                "record_id": None,
                "reason": "invalid_record",
            })

            continue

        record_id = row.get("record_id")
        mapping_id = row.get("mapping_id")

        reason = None

        if row.get("category") != "emotion":

            reason = "incorrect_category"

        elif row.get("emotion_id") != emotion_id:

            reason = "incorrect_emotion"

        elif not isinstance(mapping_id, str):

            reason = "unknown_mapping"

        elif mapping_id not in active_policy:

            reason = "unknown_mapping"

        else:

            expected_emotion, required_context = (
                active_policy[mapping_id]
            )

            if expected_emotion != emotion_id:

                reason = "mapping_emotion_mismatch"

            elif (
                required_context is not None
                and required_context not in contexts
            ):

                reason = "required_context_missing"

        if reason:

            rejected.append({
                "record_id": record_id,
                "mapping_id": mapping_id,
                "reason": reason,
            })

        else:

            selected.append(row)

    return {
        "selected": selected,
        "rejected": rejected,
        "contexts": context["contexts"],
        "distress_context": context["distress_context"],
        "policy_version": POLICY_VERSION,
    }
