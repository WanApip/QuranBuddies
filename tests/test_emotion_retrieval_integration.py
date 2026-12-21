"""Regression tests for emotion-aware knowledge retrieval."""

import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

import numpy as np

from ai_engine.chroma_knowledge_retriever import (
    ChromaKnowledgeRetriever,
)

from ai_engine.ingest_knowledge_mysql import (
    build_knowledge_chroma_records,
)


class EmotionRetrievalTests(unittest.TestCase):

    def setUp(self):

        self.row = {
            "record_id": "TEST-FEA-001-EN",
            "category": "emotion",
            "language_code": "en",
            "snippet": "Synthetic test evidence.",
            "source_id": "TEST-SOURCE",
            "source_title": "Synthetic source",
            "content_review_status": "approved",
            "verified": 1,
            "source_verified": 1,
            "provenance_count": 1,
            "approved_provenance_count": 1,
            "emotion_id": "fear",
            "mapping_id": "TEST-EMO-FEA-001",
        }

        self.relationships = [{
            "record_id": self.row["record_id"],
            "verse_id": "78:1",
        }]

        self.record = build_knowledge_chroma_records(
            [self.row],
            self.relationships,
        )[0]

        self.retriever = Mock()

        self.retriever.allow_unverified = False

        self.retriever.collection.count.return_value = 1

        self.model = Mock()

        self.model.encode_query.return_value = np.ones(
            384,
            dtype=np.float32,
        )

        self.retriever._get_embedding_model.return_value = (
            self.model
        )

        self.adapter = ChromaKnowledgeRetriever(
            retriever=self.retriever
        )

    def search(
        self,
        emotion_id="fear",
        changes=None,
        authorized=None,
        document=None,
        error=None,
    ):

        metadata = deepcopy(
            self.record["metadata"]
        )

        if changes:
            metadata.update(changes)

        if document is None:
            document = self.record["document"]

        if authorized is None:
            authorized = {
                self.record["id"]: self.record
            }

        self.retriever.collection.query.return_value = {
            "ids": [[self.record["id"]]],
            "documents": [[document]],
            "metadatas": [[metadata]],
            "distances": [[0.15]],
        }

        with patch.object(
            self.adapter,
            "_load_authorized_records",
            return_value=authorized,
            side_effect=error,
        ):

            return self.adapter.search(
                query="Synthetic query",
                category="emotion",
                language="en",
                top_k=1,
                emotion_id=emotion_id,
            )

    def test_01_authorized_matching_emotion(self):

        results = self.search()

        self.assertEqual(len(results), 1)

        self.assertEqual(
            results[0]["emotion_id"],
            "fear",
        )

        self.assertTrue(
            results[0]["approved_for_rag"]
        )

    def test_02_correct_chroma_filter(self):

        self.search()

        filters = (
            self.retriever.collection.query
            .call_args.kwargs["where"]["$and"]
        )

        self.assertIn(
            {"emotion_id": {"$eq": "fear"}},
            filters,
        )

        self.assertIn(
            {"category": {"$eq": "emotion"}},
            filters,
        )

        self.assertIn(
            {"language_code": {"$eq": "en"}},
            filters,
        )

    def test_03_wrong_requested_emotion(self):

        self.assertEqual(
            self.search(emotion_id="sadness"),
            [],
        )

    def test_04_stale_emotion_metadata(self):

        self.assertEqual(
            self.search(
                changes={"emotion_id": "worry"}
            ),
            [],
        )

    def test_05_stale_mapping_id(self):

        self.assertEqual(
            self.search(
                changes={
                    "mapping_id": "OUTDATED"
                }
            ),
            [],
        )

    def test_06_missing_emotion_metadata(self):

        self.assertEqual(
            self.search(
                changes={"emotion_id": None}
            ),
            [],
        )

    def test_07_missing_mapping_id(self):

        self.assertEqual(
            self.search(
                changes={"mapping_id": ""}
            ),
            [],
        )

    def test_08_revoked_authorization(self):

        self.assertEqual(
            self.search(authorized={}),
            [],
        )

    def test_09_unverified_index_record(self):

        self.assertEqual(
            self.search(
                changes={"verified": False}
            ),
            [],
        )

    def test_10_unverified_index_source(self):

        self.assertEqual(
            self.search(
                changes={"source_verified": False}
            ),
            [],
        )

    def test_11_missing_rag_approval(self):

        self.assertEqual(
            self.search(
                changes={"approved_for_rag": False}
            ),
            [],
        )

    def test_12_ambiguous_provenance(self):

        self.assertEqual(
            self.search(
                changes={"provenance_count": 2}
            ),
            [],
        )

    def test_13_pending_review(self):

        self.assertEqual(
            self.search(
                changes={
                    "content_review_status": "pending"
                }
            ),
            [],
        )

    def test_14_stale_document(self):

        self.assertEqual(
            self.search(
                document="Outdated synthetic document."
            ),
            [],
        )

    def test_15_stale_verse_references(self):

        self.assertEqual(
            self.search(
                changes={
                    "verse_ids_json": '["78:2"]'
                }
            ),
            [],
        )

    def test_16_wrong_language(self):

        self.assertEqual(
            self.search(
                changes={"language_code": "ms"}
            ),
            [],
        )

    def test_17_wrong_category(self):

        self.assertEqual(
            self.search(
                changes={"category": "story"}
            ),
            [],
        )

    def test_18_invalid_emotion(self):

        with self.assertRaises(ValueError):
            self.search(emotion_id="anger")

    def test_19_emotion_on_non_emotion_category(self):

        with self.assertRaises(ValueError):

            self.adapter.search(
                query="Synthetic query",
                category="tajweed",
                language="en",
                emotion_id="fear",
            )

    def test_20_emotion_normalization(self):

        results = self.search(
            emotion_id=" FEAR "
        )

        self.assertEqual(len(results), 1)

        self.assertEqual(
            results[0]["emotion_id"],
            "fear",
        )

    def test_21_backward_compatibility(self):

        results = self.search(
            emotion_id=None
        )

        self.assertEqual(len(results), 1)

        filters = (
            self.retriever.collection.query
            .call_args.kwargs["where"]["$and"]
        )

        self.assertFalse(
            any(
                "emotion_id" in item
                for item in filters
            )
        )

    def test_22_database_failure(self):

        with self.assertLogs(
            "ai_engine.chroma_knowledge_retriever",
            level="ERROR",
        ):

            results = self.search(
                error=RuntimeError(
                    "Simulated database failure"
                )
            )

        self.assertEqual(results, [])

    def test_23_empty_verified_collection(self):

        self.retriever.collection.count.return_value = 0

        results = self.adapter.search(
            query="Synthetic query",
            category="emotion",
            language="en",
            emotion_id="fear",
        )

        self.assertEqual(results, [])

        self.retriever._get_embedding_model.assert_not_called()

    def test_24_staging_rejected(self):

        self.retriever.allow_unverified = True

        with self.assertRaises(ValueError):

            ChromaKnowledgeRetriever(
                retriever=self.retriever
            )

    def test_25_missing_authoritative_mapping(self):

        row = deepcopy(self.row)

        row.pop("mapping_id")

        with self.assertRaises(ValueError):

            build_knowledge_chroma_records(
                [row],
                self.relationships,
            )

    def test_26_invalid_authoritative_emotion(self):

        row = deepcopy(self.row)

        row["emotion_id"] = "unknown"

        with self.assertRaises(ValueError):

            build_knowledge_chroma_records(
                [row],
                self.relationships,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
