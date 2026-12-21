"""Category- and language-filtered retrieval of approved knowledge records.

This adapter uses Daniel's existing verified ChromaDB collection and Afif's
existing E5 embedding implementation through ChromaRetriever. It never
searches the staging collection.
"""
from __future__ import annotations

import json
from typing import Any

from .chroma_retriever import ChromaRetriever
from .emotion_metadata import normalize_emotion_id
from .ingest_knowledge_mysql import (
    fetch_mysql_snapshot,
    build_knowledge_chroma_records,
    _load_database_connection,
)


SUPPORTED_CATEGORIES = {"tajweed", "story", "emotion"}
SUPPORTED_LANGUAGES = {"en", "ms"}


class ChromaKnowledgeRetriever:
    def __init__(self, retriever=None):
        self.retriever = retriever or ChromaRetriever(
            allow_unverified=False
        )
        if getattr(self.retriever, "allow_unverified", False):
            raise ValueError(
                "Production knowledge retrieval cannot use the staging collection."
            )

    @staticmethod
    def _load_authorized_records():
        """Read current production-authorized MySQL evidence."""
        connection = _load_database_connection()

        try:
            rows, relationships = fetch_mysql_snapshot(
                connection
            )
        finally:
            connection.close()

        records = build_knowledge_chroma_records(
            rows,
            relationships
        )

        return {
            record["id"]: record
            for record in records
            if record["verified_eligible"]
            and json.loads(
                record["metadata"]["verse_ids_json"]
            )
        }

    @staticmethod
    def _decode_verse_ids(value: Any) -> list[str]:
        if isinstance(value, list):
            return [item for item in value if isinstance(item, str)]
        if not isinstance(value, str):
            return []
        try:
            decoded = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return []
        if not isinstance(decoded, list):
            return []
        return [item for item in decoded if isinstance(item, str)]

    def search(
        self,
        query: str,
        category: str,
        language: str,
        top_k: int = 3, emotion_id: str | None = None
    ) -> list[dict]:
        if not isinstance(query, str) or not query.strip():
            return []
        category = (category or "").strip().lower()
        language = (language or "").strip().lower()
        if category not in SUPPORTED_CATEGORIES:
            raise ValueError("Unsupported knowledge category.")
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError("language must be 'en' or 'ms'.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer.")

        if emotion_id is not None:
            if category != "emotion":
                raise ValueError(
                    "emotion_id is only valid for emotion retrieval."
                )

            emotion_id = normalize_emotion_id(emotion_id)

        collection = self.retriever.collection
        available = int(collection.count())
        if available == 0:
            return []

        embedding_model = self.retriever._get_embedding_model()
        vector = embedding_model.encode_query(query.strip())
        if hasattr(vector, "tolist"):
            vector = vector.tolist()

        where = {
            "$and": [
                {"record_type": {"$eq": "knowledge_record"}},
                {"category": {"$eq": category}},
                {"language_code": {"$eq": language}},
            ]
        }

        if emotion_id is not None:
            where["$and"].append(
                {"emotion_id": {"$eq": emotion_id}}
            )

        response = collection.query(
            query_embeddings=[vector],
            n_results=min(top_k, available),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        ids = (response.get("ids") or [[]])[0]
        documents = (response.get("documents") or [[]])[0]
        metadatas = (response.get("metadatas") or [[]])[0]
        distances = (response.get("distances") or [[]])[0]

        if not ids:
            return []

        # Fail closed if the authoritative database cannot
        # confirm current approval.
        try:
            authorized = self._load_authorized_records()
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "Live knowledge authorization failed."
            )
            return []

        results = []
        for chroma_id, document, metadata, distance in zip(
            ids, documents, metadatas, distances
        ):
            metadata = metadata or {}

            # Defence in depth: never trust collection membership alone.
            if metadata.get("record_type") != "knowledge_record":
                continue
            if metadata.get("category") != category:
                continue
            if metadata.get("language_code") != language:
                continue
            if metadata.get("verified") is not True:
                continue
            if metadata.get("source_verified") is not True:
                continue
            if metadata.get("content_review_status") != "approved":
                continue
            if not isinstance(document, str) or not document.strip():
                continue

            current = authorized.get(chroma_id)

            if current is None:
                continue

            current_metadata = current["metadata"]

            if metadata.get("approved_for_rag") is not True:
                continue

            if metadata.get("provenance_count") != 1:
                continue

            if document != current["document"]:
                continue

            fields_to_compare = (
                "record_id",
                "record_type",
                "category",
                "language_code",
                "source_id",
                "source_title",
                "source_publisher",
                "source_url",
                "source_attribution",
                "verified",
                "source_verified",
                "content_review_status",
                "approved_for_rag",
                "provenance_count",
                "verse_ids_json",
            )

            if any(
                metadata.get(field)
                != current_metadata.get(field)
                for field in fields_to_compare
            ):
                continue

            if category == "emotion":
                if metadata.get("emotion_id") != current_metadata.get("emotion_id"):
                    continue

                if metadata.get("mapping_id") != current_metadata.get("mapping_id"):
                    continue

                try:
                    current_emotion = normalize_emotion_id(
                        current_metadata.get("emotion_id")
                    )
                except ValueError:
                    continue

                if not current_metadata.get("mapping_id"):
                    continue

                if emotion_id is not None and current_emotion != emotion_id:
                    continue

            results.append({
                "record_id": str(metadata.get("record_id") or chroma_id),
                "category": category,
                "verse_ids": self._decode_verse_ids(
                    metadata.get("verse_ids_json")
                ),
                "snippet": document,
                "language": language,
                "score": max(-1.0, min(1.0, 1.0 - float(distance))),
                "source_id": str(metadata.get("source_id") or ""),
                "verified": True,
                "content_review_status": "approved",
                "source_verified": True,
                "approved_for_rag": True,
                "source_title": metadata.get("source_title"),
                "source_url": metadata.get("source_url"),
                "source_attribution": metadata.get("source_attribution"),
            })

        if category == "emotion":
            for result in results:
                current = authorized.get(
                    f"knowledge:{result['record_id']}"
                )

                if current is not None:
                    result["emotion_id"] = current["metadata"]["emotion_id"]
                    result["mapping_id"] = current["metadata"]["mapping_id"]

        return results
