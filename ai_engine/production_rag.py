"""Production RAG orchestration using MySQL and verified ChromaDB adapters."""
from __future__ import annotations

import time

from .conversation_context import Context, resolve
from .evidence_formatter import format_evidence, valid_verse_id
from .prompt_builder import build_prompt, check_output, fallback
from .query_router import QueryRouter
from .exact_verse_response import build_exact_response
from .emotion_context import filter_contextual_evidence
from .production_output_validator import validate_production_output
from .citation_traceability import build_citation_details


INTENT_CATEGORY = {
    "tajweed_general": "tajweed",
    "tajweed_verse": "tajweed",
    "story": "story",
    "emotion": "emotion",
}


class ProductionRAG:
    def __init__(
        self,
        retriever,
        verse_service,
        llm,
        *,
        router=None,
        top_k=3,
    ):
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
            raise ValueError("top_k must be an integer between 1 and 10.")
        if getattr(getattr(retriever, "retriever", None), "allow_unverified", False):
            raise ValueError("Production RAG cannot use unverified ChromaDB retrieval.")
        self.router = router or QueryRouter(production=True)
        self.retriever = retriever
        self.verse_service = verse_service
        self.llm = llm
        self.top_k = top_k

    @staticmethod
    def _result(language, *, route="local", intent="unsupported"):
        return {
            "status": "success",
            "detected_language": language,
            "intent": intent,
            "route": route,
            "answer": "",
            "citations": [],
            "citation_details": [],
            "verses": [],
            "tajweed_annotations": [],
            "confidence_status": "insufficient_evidence",
            "api_attempted": False,
            "issues": [],
            "usage": {},
            "evidence_source_ids": [],
            "processing_ms": 0.0,
            "followup_action": None,
            "rewritten_query": None,
        }

    def chat(self, message: str, context: Context | None = None) -> dict:
        started = time.perf_counter()
        context = context or Context()
        language = context.language if context.language in {"en", "ms"} else "en"
        result = self._result(language)

        def finish(
            answer_obj,
            *,
            route=None,
            intent=None,
            issues=(),
            usage=None,
            api_attempted=False,
            evidence=None,
            confidence=None,
            verses=None,
            annotations=None,
        ):
            result["answer"] = answer_obj.get("answer", "")
            result["citations"] = list(answer_obj.get("citations") or [])
            result["confidence_status"] = (
                confidence or answer_obj.get("status") or "insufficient_evidence"
            )
            if route is not None:
                result["route"] = route
            if intent is not None:
                result["intent"] = intent
            result["issues"] = list(issues)
            result["usage"] = usage or {}
            result["api_attempted"] = bool(api_attempted)
            result["evidence_source_ids"] = sorted({
                row.get("source_id")
                for row in (evidence or [])
                if isinstance(row.get("source_id"), str) and row.get("source_id")
            })
            result["citation_details"] = self._citation_details(
                answer_obj.get("citations") or [], evidence or []
            )
            result["verses"] = verses or []
            result["tajweed_annotations"] = annotations or []
            result["processing_ms"] = round(
                (time.perf_counter() - started) * 1000, 3
            )
            return result

        if not isinstance(message, str) or not message.strip() or len(message) > 2000:
            lang = language
            return finish(
                {
                    "status": "clarification",
                    "answer": (
                        "Please enter a question."
                        if lang == "en"
                        else "Sila masukkan soalan."
                    ),
                    "citations": [],
                },
                confidence="clarification",
            )

        try:
            follow = resolve(message, context)
            routed = self.router.route(
                follow["query"],
                previous_language=context.language or None,
            )
            if routed.get("route") == "safety_review":

                result["detected_language"] = routed.get(
                    "detected_language"
                )

                return finish(
                    {
                        "status": "safety_review",
                        "answer": routed["answer"],
                        "citations": [],
                    },
                    route="safety_review",
                    intent="safety_review",
                    confidence="safety_review",
                )

            language = follow["language"] or routed.get("detected_language")
            if language not in {"en", "ms"}:
                from .language_detector import get_clarification_message
                return finish(
                    {
                        "status": "clarification",
                        "answer": get_clarification_message(),
                        "citations": [],
                    },
                    route="clarification",
                    confidence="clarification",
                )

            result["detected_language"] = language
            result["followup_action"] = follow.get("action")
            result["rewritten_query"] = follow.get("query")

            if follow.get("missing"):
                answer = (
                    "Please specify the topic or verse you mean."
                    if language == "en"
                    else "Sila nyatakan topik atau ayat yang dimaksudkan."
                )
                return finish(
                    {"status": "clarification", "answer": answer, "citations": []},
                    route="clarification",
                    confidence="clarification",
                )

            route = routed.get("route")
            intent = routed.get("intent")
            if route not in {"semantic", "exact_verse"}:
                answer = routed.get("answer") or fallback(language)["answer"]
                status = (
                    "clarification" if route in {"clarification", "invalid"}
                    else "unsupported"
                )
                return finish(
                    {"status": status, "answer": answer, "citations": []},
                    route=route or "abstain",
                    intent=intent,
                    confidence=status,
                )

            if intent in {"translation", "verse_read"}:

                reference = routed.get("reference") or {}

                verse_id = reference.get("verse_id")

                if (
                    route != "exact_verse"
                    or reference.get("status") != "valid"
                    or not valid_verse_id(verse_id)
                ):
                    return finish(
                        fallback(language),
                        route="abstain",
                        intent=intent,
                        issues=["invalid_exact_reference"],
                    )

                verse = self.verse_service.get_verse(
                    verse_id
                )

                exact = build_exact_response(
                    verse,
                    verse_id,
                    intent,
                    language,
                    translation_language=(
                        follow.get("translation_language")
                        or routed.get("translation_language")
                        or language
                    ),
                )

                if exact["answer"]["status"] == "answered":

                    context.topic = follow["query"]
                    context.language = language
                    context.intent = intent
                    context.verse_id = verse_id

                    context.translation_language = (
                        (
                            follow.get("translation_language")
                            or routed.get("translation_language")
                            or language
                        )
                        if intent == "translation"
                        else None
                    )

                return finish(
                    exact["answer"],
                    route="exact_verse",
                    intent=intent,
                    evidence=exact["evidence"],
                    verses=exact["verses"],
                    api_attempted=False,
                )

            category = INTENT_CATEGORY.get(intent)
            if category is None:
                return finish(
                    fallback(language),
                    route=route,
                    intent=intent,
                    issues=["unsupported_intent"],
                )

            reference = routed.get("reference") or {}
            verse_id = (
                reference.get("verse_id")
                if reference.get("status") == "valid"
                else None
            )
            if route == "exact_verse" and not valid_verse_id(verse_id):
                return finish(
                    {
                        "status": "clarification",
                        "answer": (
                            "Please provide one valid Juz 30 verse reference."
                            if language == "en"
                            else "Sila berikan satu rujukan ayat Juz 30 yang sah."
                        ),
                        "citations": [],
                    },
                    route="clarification",
                    intent=intent,
                    confidence="clarification",
                )

            emotion_id = None

            if category == "emotion":
                from .emotion_metadata import SUPPORTED_EMOTIONS

                emotion_id = routed.get("emotion_id")

                if emotion_id not in SUPPORTED_EMOTIONS:
                    return finish(
                        fallback(language),
                        route=route,
                        intent=intent,
                        issues=["missing_emotion_classification"],
                    )

            if route == "exact_verse" and category == "tajweed":
                records = self.verse_service.lookup(
                    verse_id,
                    language=language,
                )
            else:
                retrieval_options = {
                    "category": category,
                    "language": language,
                    "top_k": max(self.top_k * 5, 10),
                }

                if emotion_id is not None:
                    retrieval_options["emotion_id"] = emotion_id

                records = self.retriever.search(
                    follow["query"],
                    **retrieval_options,
                )
                if route == "exact_verse":
                    records = [
                        row for row in records
                        if verse_id in (row.get("verse_ids") or [])
                    ]

            # Fail closed even if a custom retriever returns unsafe rows.
            eligible = [
                row for row in records
                if isinstance(row, dict)
                and row.get("category") == category
                and row.get("language") == language
                and row.get("verified") is True
                and row.get("source_verified") is True
                and row.get("content_review_status") == "approved"
                and row.get("approved_for_rag") is True
                and (
                    category != "emotion"
                    or (
                        row.get("emotion_id") == emotion_id
                        and isinstance(row.get("mapping_id"), str)
                        and bool(row["mapping_id"].strip())
                    )
                )
            ]
            # B2: Apply contextual filtering only after
            # the production authorization checks have passed.
            if category == "emotion":

                contextual = filter_contextual_evidence(
                    follow["query"],
                    emotion_id,
                    eligible,
                )

                if eligible and not contextual["selected"]:

                    return finish(
                        fallback(language),
                        route=route,
                        intent=intent,
                        issues=[
                            "no_contextually_eligible_evidence"
                        ],
                    )

                eligible = contextual["selected"]

            selected = format_evidence(
                eligible,
                category,
                verse_id if route == "exact_verse" else None,
            )[:self.top_k]
            source_rows = {
                row.get("record_id"): row
                for row in eligible
                if isinstance(row, dict)
            }
            for selected_row in selected:
                original = source_rows.get(selected_row.get("record_id"), {})
                for field in ("source_title", "source_url", "source_attribution"):
                    selected_row[field] = original.get(field)

            if not selected:
                return finish(
                    fallback(language),
                    route=route,
                    intent=intent,
                    evidence=[],
                )

            question = follow["query"]

            followup_instructions = {
                "simplify": (
                    "Explain this topic using simpler language "
                    "without adding unsupported facts."
                ),
                "summarize": (
                    "Provide a concise summary of the supplied "
                    "evidence for this topic."
                ),
                "examples": (
                    "Provide an example only if explicitly "
                    "supported by the supplied evidence. "
                    "Otherwise, state that no reviewed example "
                    "is available."
                ),
                "elaborate": (
                    "Explain this topic in greater detail using "
                    "only the supplied reviewed evidence."
                ),
            }

            instruction = followup_instructions.get(
                follow.get("action")
            )

            if instruction:
                question += "\nFollow-up request: " + instruction
            plan = build_prompt(
                question,
                language,
                intent,
                selected,
                verse_id if route == "exact_verse" else None,
            )
            if plan["local_response"] is not None:
                return finish(
                    plan["local_response"],
                    route=route,
                    intent=intent,
                    evidence=selected,
                )

            result["api_attempted"] = True

            try:

                raw = self.llm.generate(
                    plan["messages"],
                    json_mode=True,
                )

            except Exception:

                # Never expose raw provider messages,
                # request headers, or credentials.

                return finish(
                    fallback(language),
                    route=route,
                    intent=intent,
                    issues=["llm_generation_failed"],
                    api_attempted=True,
                    evidence=selected,
                )
            answer_obj, issues = check_output(plan, raw)

            if not issues:

                issues = validate_production_output(
                    answer_obj,
                    selected,
                    raw,
                )

            if issues:
                return finish(
                    fallback(language),
                    route=route,
                    intent=intent,
                    issues=issues,
                    usage=self._usage(raw),
                    api_attempted=True,
                    evidence=selected,
                )

            if answer_obj.get("status") == "answered":
                context.topic = follow["query"]
                context.language = language
                context.intent = intent
                context.verse_id = verse_id
                context.translation_language = None

            if answer_obj.get("status") != "answered":

                return finish(
                    answer_obj,
                    route=route,
                    intent=intent,
                    issues=issues,
                    usage=self._usage(raw),
                    api_attempted=True,
                    evidence=selected,
                )

            cited_sources = set(
                answer_obj.get("citations", [])
            )

            verses = []
            if route == "exact_verse" and hasattr(self.verse_service, "get_verse"):
                verse = self.verse_service.get_verse(verse_id)
                if verse:
                    verses = [verse]

            annotations = []

            if route == "exact_verse" and category == "tajweed":

                selected_ids = {
                    row["record_id"]
                    for row in selected
                    if row["source_id"] in cited_sources
                }

                get_annotations = getattr(
                    self.verse_service,
                    "get_annotations",
                    None,
                )

                if callable(get_annotations) and verses:

                    display_rows = get_annotations(verse_id)

                    if isinstance(display_rows, list):

                        verse = verses[0]

                        for row in display_rows:

                            if not isinstance(row, dict):
                                continue

                            if row.get("annotation_id") not in selected_ids:
                                continue

                            if row.get("source_id") not in cited_sources:
                                continue

                            if row.get("verse_id") != verse_id:
                                continue

                            if row.get("verified") is not True:
                                continue

                            if row.get("approved_for_public_display") is not True:
                                continue

                            if row.get("offset_unit") != "utf16":
                                continue

                            if row.get("text_edition") != verse.get("text_edition"):
                                continue

                            if row.get("text_version") != verse.get("text_version"):
                                continue

                            if row.get("verse_text_sha256") != verse.get("arabic_text_sha256"):
                                continue

                            from .tajweed_integrity import (
                                extract_utf16_phrase,
                                valid_sha256,
                            )

                            import hashlib

                            text = verse.get("arabic_text")
                            digest = verse.get("arabic_text_sha256")

                            if not isinstance(text, str):
                                continue

                            if not valid_sha256(digest):
                                continue

                            if hashlib.sha256(text.encode("utf-8")).hexdigest() != digest.lower():
                                continue

                            try:
                                phrase = extract_utf16_phrase(
                                    text,
                                    row.get("start_offset"),
                                    row.get("end_offset"),
                                )
                            except ValueError:
                                continue

                            if phrase != row.get("reviewed_phrase"):
                                continue

                            annotations.append(dict(row))

            return finish(
                answer_obj,
                route=route,
                intent=intent,
                issues=issues,
                usage=self._usage(raw),
                api_attempted=True,
                evidence=selected,
                verses=verses,
                annotations=annotations,
            )

        except Exception as exc:
            # Do not leak SQL details, provider messages, or credentials.
            return finish(
                fallback(language),
                route="error",
                intent=result.get("intent"),
                issues=[type(exc).__name__],
                confidence="insufficient_evidence",
                api_attempted=result.get(
                    "api_attempted", False
                ),
            )

    @staticmethod
    def _usage(raw):
        if not isinstance(raw, dict):
            return {}
        fields = (
            "model", "request_id", "processing_ms", "input_tokens",
            "output_tokens", "total_tokens", "estimated_cost_min_usd",
            "estimated_cost_max_usd",
        )
        return {key: raw.get(key) for key in fields if raw.get(key) is not None}

    @staticmethod
    def _citation_details(citation_ids, evidence):

        return build_citation_details(
            citation_ids,
            evidence,
        )
