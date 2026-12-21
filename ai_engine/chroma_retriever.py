"""ChromaDB semantic retrieval using Afif's E5EmbeddingModel.

Production retrieval defaults to the verified collection. Pending content is
available only when allow_unverified=True is explicitly selected for testing.
"""

from __future__ import annotations

from .chroma_store import (
    ChromaStore,
    STAGING_COLLECTION,
    VERIFIED_COLLECTION,
)


import logging

from .quran_live_authorization import (
    load_authorized_quran_records,
    matches_authorized_record,
)


SUPPORTED_LANGUAGES = {"ar", "en", "ms"}


class ChromaRetriever:
    def __init__(
        self,
        allow_unverified: bool = False,
        embedding_model=None,
        store=None,
    ):
        self.allow_unverified = bool(allow_unverified)
        self.collection_name = (
            STAGING_COLLECTION if self.allow_unverified else VERIFIED_COLLECTION
        )
        self.store = store or ChromaStore()
        self.collection = self.store.get_collection(self.collection_name)

        # Keep model loading lazy. The verified collection is currently empty
        # while religious review is pending, so production API health/search
        # should not download or initialise E5 until there is content to search.
        self.embedding_model = embedding_model

    def _get_embedding_model(self):
        if self.embedding_model is None:
            from .embeddings import E5EmbeddingModel
            self.embedding_model = E5EmbeddingModel(device="cpu")
        return self.embedding_model

    @staticmethod
    def _load_authorized_records():

        return load_authorized_quran_records()


    def get_arabic_text(self, verse_id: str) -> str | None:
        """Return the Arabic companion verse from the same collection, if indexed."""
        if not isinstance(verse_id, str) or not verse_id.strip():
            return None

        record_id = f"verse:{verse_id}:ar"
        if self.allow_unverified:

            response = self.collection.get(
                ids=[record_id],
                include=["documents"],
            )

            documents = response.get("documents") or []

            return documents[0] if documents else None

        if self.collection.count() == 0:
            return None

        try:

            authorized = self._load_authorized_records()

        except Exception:

            logging.getLogger(__name__).warning(
                "Live Arabic authorization failed."
            )

            return None

        if record_id not in authorized:
            return None

        response = self.collection.get(
            ids=[record_id],
            include=["documents", "metadatas"],
        )

        ids = response.get("ids") or []
        documents = response.get("documents") or []
        metadatas = response.get("metadatas") or []

        if not (
            len(ids)
            == len(documents)
            == len(metadatas)
            == 1
        ):
            return None

        if ids[0] != record_id:
            return None

        if not matches_authorized_record(
            record_id,
            documents[0],
            metadatas[0],
            authorized,
        ):
            return None

        return documents[0]

    def search(
        self,
        query: str,
        top_k: int = 3,
        language: str | None = None,
    ) -> list[dict]:
        if not isinstance(query, str):
            raise TypeError("Query must be a string.")
        query = query.strip()
        if not query or top_k <= 0:
            return []

        if language is not None:
            language = language.strip().lower()
            if language not in SUPPORTED_LANGUAGES:
                raise ValueError(
                    "language must be one of: ar, en, ms, or None for all languages."
                )

        available = int(self.collection.count())
        if available == 0:
            return []

        authorized = None

        if not self.allow_unverified:

            try:

                authorized = self._load_authorized_records()

            except Exception:

                logging.getLogger(__name__).warning(
                    "Live Quran authorization failed."
                )

                return []

            if not authorized:
                return []

        query_vector = self._get_embedding_model().encode_query(query)
        query_kwargs = {
            "query_embeddings": [query_vector.tolist()],
            "n_results": min(int(top_k), available),
            "include": ["documents", "metadatas", "distances"],
        }
        document_filter = {
            "record_type": {
                "$in": ["arabic_verse", "translation"]
            }
        }

        if language is not None:
            query_kwargs["where"] = {
                "$and": [
                    document_filter,
                    {"language_code": {"$eq": language}},
                ]
            }
        else:
            query_kwargs["where"] = document_filter

        response = self.collection.query(**query_kwargs)

        ids = (response.get("ids") or [[]])[0]
        documents = (response.get("documents") or [[]])[0]
        metadatas = (response.get("metadatas") or [[]])[0]
        distances = (response.get("distances") or [[]])[0]

        if not (
            len(ids)
            == len(documents)
            == len(metadatas)
            == len(distances)
        ):
            return []

        results = []
        for record_id, document, metadata, distance in zip(
            ids, documents, metadatas, distances
        ):
            metadata = metadata or {}

            if not self.allow_unverified:

                if not matches_authorized_record(
                    record_id,
                    document,
                    metadata,
                    authorized,
                ):
                    continue

                if (
                    language is not None
                    and metadata.get("language_code") != language
                ):
                    continue

            # Chroma cosine distance = 1 - cosine similarity.
            score = max(-1.0, min(1.0, 1.0 - float(distance)))
            verse_id = metadata.get("verse_id")
            result = {
                "record_id": metadata.get("record_id", record_id),
                "category": metadata.get("category", metadata.get("record_type", "")),
                "verse_ids": [verse_id] if verse_id else [],
                "snippet": document,
                "language": metadata.get("language_code", ""),
                "score": score,
                "source_id": metadata.get("source_id", ""),
                "verified": bool(metadata.get("verified", False)),
                "record_type": metadata.get("record_type", ""),
                "verse_id": verse_id,
                "surah_no": metadata.get("surah_no"),
                "ayah_no": metadata.get("ayah_no"),
                "content_review_status": metadata.get("content_review_status", "pending"),
                "scope": metadata.get("scope", "Juz 30"),
                "translator": metadata.get("translator"),
                "quranenc_record_id": metadata.get("quranenc_record_id"),
                "footnotes": metadata.get("footnotes"),
                "source_title": metadata.get("source_title"),
                "source_publisher": metadata.get("source_publisher"),
                "source_url": metadata.get("source_url"),
                "source_attribution": metadata.get("source_attribution"),
            }
            results.append(result)

        return results
