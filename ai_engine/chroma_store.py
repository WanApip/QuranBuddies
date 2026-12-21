"""Persistent ChromaDB storage for QuranBuddies.

This module deliberately does not import or modify Afif's embedding code.
Embeddings are supplied by the caller so indexing and retrieval use the
same E5EmbeddingModel implementation.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]

STAGING_COLLECTION = "quranbuddies_juz30_staging"
VERIFIED_COLLECTION = "quranbuddies_juz30_verified"
ALLOWED_COLLECTIONS = {STAGING_COLLECTION, VERIFIED_COLLECTION}


def default_persist_directory() -> Path:
    configured = os.getenv("CHROMA_PERSIST_DIR")
    if configured:
        path = Path(configured).expanduser()
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path
    return PROJECT_ROOT / "storage" / "chroma"


def create_chroma_client(persist_directory: str | Path | None = None):
    """Create a local persistent Chroma client."""
    try:
        import chromadb
    except ImportError as exc:
        raise RuntimeError(
            "ChromaDB is not installed. Install the AI requirements first."
        ) from exc

    path = Path(persist_directory) if persist_directory else default_persist_directory()
    path = path.expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path))


class ChromaStore:
    """Small wrapper around the two project collections."""

    def __init__(self, client=None, persist_directory: str | Path | None = None):
        self.client = client or create_chroma_client(persist_directory)

    def get_collection(self, collection_name: str):
        if collection_name not in ALLOWED_COLLECTIONS:
            raise ValueError(f"Unsupported QuranBuddies collection: {collection_name}")
        return self.client.get_or_create_collection(
            name=collection_name,
            metadata={
                "hnsw:space": "cosine",
                "project": "QuranBuddies",
                "scope": "Juz 30",
            },
        )

    def upsert_documents(
        self,
        collection_name: str,
        ids: Sequence[str],
        documents: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
        embeddings,
        batch_size: int = 128,
    ) -> int:
        """Upsert documents in batches. IDs must be deterministic."""
        lengths = {len(ids), len(documents), len(metadatas), len(embeddings)}
        if len(lengths) != 1:
            raise ValueError("IDs, documents, metadata and embeddings must have equal lengths.")
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero.")
        if not ids:
            return 0

        collection = self.get_collection(collection_name)
        total = len(ids)
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            collection.upsert(
                ids=list(ids[start:end]),
                documents=list(documents[start:end]),
                metadatas=list(metadatas[start:end]),
                embeddings=embeddings[start:end].tolist()
                if hasattr(embeddings[start:end], "tolist")
                else [list(vector) for vector in embeddings[start:end]],
            )
        return total

    def prune_stale_ids(
        self,
        collection_name: str,
        keep_ids: set[str],
        batch_size: int = 500,
        *,
        record_types: set[str],
    ) -> int:
        """Remove stale records only within explicitly managed record types."""

        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero.")

        allowed_types = {
            "arabic_verse",
            "translation",
            "knowledge_record",
        }

        if not isinstance(record_types, (set, frozenset)):
            raise ValueError("record_types must be a non-empty set.")

        if not record_types or not record_types <= allowed_types:
            raise ValueError("Invalid or empty pruning record types.")

        collection = self.get_collection(collection_name)

        existing = collection.get(
            where={
                "record_type": {
                    "$in": sorted(record_types)
                }
            },
            include=["metadatas"],
        )

        existing_ids = existing.get("ids") or []
        metadatas = existing.get("metadatas") or []

        if len(existing_ids) != len(metadatas):
            raise RuntimeError("Incomplete pruning metadata.")

        stale_ids = []

        for record_id, metadata in zip(existing_ids, metadatas):

            if not isinstance(metadata, dict):
                continue

            if metadata.get("record_type") not in record_types:
                continue

            if record_id not in keep_ids:
                stale_ids.append(record_id)

        for start in range(0, len(stale_ids), batch_size):
            collection.delete(
                ids=stale_ids[start:start + batch_size]
            )

        return len(stale_ids)

    def count(self, collection_name: str) -> int:
        return int(self.get_collection(collection_name).count())
