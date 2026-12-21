
import json
from pathlib import Path

import numpy as np

if __package__:
    from .embeddings import E5EmbeddingModel
else:
    from embeddings import E5EmbeddingModel


BASE_DIR = Path(__file__).resolve().parent

DEFAULT_DATASET = (
    BASE_DIR / "data" / "sample_knowledge.json"
)


class SemanticRetriever:

    def __init__(
        self,
        dataset_path=None,
        allow_unverified=False,
        embedding_model=None
    ):

        if dataset_path is None:
            dataset_path = DEFAULT_DATASET

        self.dataset_path = Path(dataset_path)

        self.allow_unverified = (
            allow_unverified
        )

        with open(
            self.dataset_path,
            "r",
            encoding="utf-8"
        ) as file:

            records = json.load(file)

        self.knowledge = [
            record
            for record in records
            if record["verified"] is True
            or self.allow_unverified
        ]

        if not self.knowledge:

            raise ValueError(
                "No eligible knowledge records found."
            )

        if embedding_model is None:

            embedding_model = E5EmbeddingModel()

        self.embedding_model = embedding_model

        self.documents = [
            record["snippet"]
            for record in self.knowledge
        ]

        print("\nGenerating document embeddings...")

        self.document_vectors = (
            self.embedding_model.encode_documents(
                self.documents
            )
        )

        print(
            "Document embeddings created:",
            self.document_vectors.shape
        )

    def search(self, query, top_k=3):

        if not isinstance(query, str):

            raise TypeError(
                "Query must be a string."
            )

        query = query.strip()

        if not query or top_k <= 0:

            return []

        query_vector = (
            self.embedding_model.encode_query(
                query
            )
        )

        # Both query and document vectors
        # are already L2-normalised.
        scores = (
            self.document_vectors @ query_vector
        )

        scores = np.clip(scores, -1.0, 1.0)

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: (
                -float(scores[index]),
                self.knowledge[index]["record_id"]
            )
        )

        results = []

        for index in ranked_indices[:top_k]:

            record = self.knowledge[index]

            results.append({
                "record_id": record["record_id"],
                "category": record["category"],
                "verse_ids": record["verse_ids"],
                "snippet": record["snippet"],
                "language": record["language"],
                "score": float(scores[index]),
                "source_id": record["source_id"],
                "verified": record["verified"]
            })

        return results
