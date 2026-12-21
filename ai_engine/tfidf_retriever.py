
import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


BASE_DIR = Path(__file__).resolve().parent

DEFAULT_DATASET = (
    BASE_DIR / "data" / "sample_knowledge.json"
)


class TFIDFRetriever:

    def __init__(
        self,
        dataset_path=None,
        allow_unverified=False
    ):

        if dataset_path is None:
            dataset_path = DEFAULT_DATASET

        self.dataset_path = Path(dataset_path)
        self.allow_unverified = allow_unverified

        with open(
            self.dataset_path,
            "r",
            encoding="utf-8"
        ) as file:

            records = json.load(file)

        # Production retrieval must use verified records.
        # Unverified records are allowed only for explicit staging review.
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

        # Use the same bilingual corpus for both languages.
        self.documents = [
            record["snippet"]
            for record in self.knowledge
        ]

        # Unigrams and bigrams for keyword retrieval.
        self.vectorizer = TfidfVectorizer(
            lowercase=True,
            ngram_range=(1, 2),
            sublinear_tf=True,
            norm="l2"
        )

        # Build document vectors once.
        self.document_vectors = (
            self.vectorizer.fit_transform(
                self.documents
            )
        )

    def search(self, query, top_k=3):

        if not isinstance(query, str):
            raise TypeError(
                "Query must be a string."
            )

        query = query.strip()

        if not query or top_k <= 0:
            return []

        # Convert the user query into a TF-IDF vector.
        query_vector = (
            self.vectorizer.transform([query])
        )

        # No matching vocabulary.
        if query_vector.nnz == 0:
            return []

        # Calculate query-to-document cosine similarity.
        scores = cosine_similarity(
            query_vector,
            self.document_vectors
        )[0]

        # Rank documents by similarity.
        # Record ID provides deterministic tie-breaking.
        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: (
                -float(scores[index]),
                self.knowledge[index]["record_id"]
            )
        )

        results = []

        for index in ranked_indices:

            score = float(scores[index])

            if score <= 0:
                continue

            record = self.knowledge[index]

            result = {
                "record_id": record["record_id"],
                "category": record["category"],
                "verse_ids": record["verse_ids"],
                "snippet": record["snippet"],
                "language": record["language"],
                "score": score,
                "source_id": record["source_id"],
                "verified": record["verified"]
            }

            results.append(result)

            if len(results) >= top_k:
                break

        return results
