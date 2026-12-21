import pytest
from unittest.mock import Mock

from ai_engine.chroma_store import (
    ChromaStore,
    STAGING_COLLECTION,
    VERIFIED_COLLECTION,
)


QURAN_TYPES = {"arabic_verse", "translation"}


def make_store():

    collection = Mock()

    collection.get.return_value = {
        "ids": [
            "verse:78:1:ar",
            "verse:78:2:ar",
            "translation:78:1:en",
            "knowledge:STORY-001",
            "knowledge:TAJWEED-001",
            "knowledge:EMOTION-001",
            "unknown-record",
        ],
        "metadatas": [
            {"record_type": "arabic_verse"},
            {"record_type": "arabic_verse"},
            {"record_type": "translation"},
            {"record_type": "knowledge_record"},
            {"record_type": "knowledge_record"},
            {"record_type": "knowledge_record"},
            {},
        ],
    }

    client = Mock()
    client.get_or_create_collection.return_value = collection

    return ChromaStore(client=client), collection


def test_pruning_preserves_feature_knowledge():

    store, collection = make_store()

    count = store.prune_stale_ids(
        STAGING_COLLECTION,
        {"verse:78:1:ar"},
        record_types=QURAN_TYPES,
    )

    assert count == 2

    collection.delete.assert_called_once_with(
        ids=[
            "verse:78:2:ar",
            "translation:78:1:en",
        ]
    )


def test_empty_quran_snapshot_preserves_knowledge():

    store, collection = make_store()

    count = store.prune_stale_ids(
        VERIFIED_COLLECTION,
        set(),
        record_types=QURAN_TYPES,
    )

    assert count == 3

    collection.delete.assert_called_once_with(
        ids=[
            "verse:78:1:ar",
            "verse:78:2:ar",
            "translation:78:1:en",
        ]
    )


def test_query_is_restricted_by_record_type():

    store, collection = make_store()

    store.prune_stale_ids(
        STAGING_COLLECTION,
        set(),
        record_types=QURAN_TYPES,
    )

    collection.get.assert_called_once_with(
        where={
            "record_type": {
                "$in": ["arabic_verse", "translation"]
            }
        },
        include=["metadatas"],
    )


def test_unscoped_pruning_is_rejected():

    store, collection = make_store()

    with pytest.raises(TypeError):
        store.prune_stale_ids(
            STAGING_COLLECTION,
            set(),
        )

    collection.delete.assert_not_called()


def test_empty_record_type_scope_is_rejected():

    store, collection = make_store()

    with pytest.raises(ValueError):
        store.prune_stale_ids(
            STAGING_COLLECTION,
            set(),
            record_types=set(),
        )

    collection.delete.assert_not_called()


def test_invalid_record_type_is_rejected():

    store, collection = make_store()

    with pytest.raises(ValueError):
        store.prune_stale_ids(
            STAGING_COLLECTION,
            set(),
            record_types={"unknown"},
        )

    collection.delete.assert_not_called()


def test_incomplete_metadata_is_rejected():

    store, collection = make_store()

    collection.get.return_value = {
        "ids": ["verse:78:1:ar"],
        "metadatas": [],
    }

    with pytest.raises(RuntimeError):
        store.prune_stale_ids(
            STAGING_COLLECTION,
            set(),
            record_types=QURAN_TYPES,
        )

    collection.delete.assert_not_called()


def test_no_stale_records_means_no_deletion():

    store, collection = make_store()

    count = store.prune_stale_ids(
        STAGING_COLLECTION,
        {
            "verse:78:1:ar",
            "verse:78:2:ar",
            "translation:78:1:en",
        },
        record_types=QURAN_TYPES,
    )

    assert count == 0
    collection.delete.assert_not_called()
