from copy import deepcopy
from unittest.mock import Mock

import hashlib
import numpy as np
import pytest

from ai_engine.chroma_retriever import ChromaRetriever

from ai_engine.quran_live_authorization import (
    valid_arabic_integrity,
    build_authorized_quran_records,
    matches_authorized_record,
)


ARABIC_ID = "verse:78:1:ar"

TRANSLATION_ID = (
    "translation:78:1:en:TEST-EN:1.0:1"
)


def verse():

    text = "Synthetic verse integrity fixture"

    return {
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "arabic_text": text,

        "arabic_text_sha256": hashlib.sha256(
            text.encode("utf-8")
        ).hexdigest(),

        "arabic_source_id": "TEST-AR",
        "text_edition": "Synthetic",
        "text_version": "1.0",

        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
        "scope": "Juz 30",

        "source_title": "Synthetic Arabic source",
    }


def translation():

    return {
        "translation_id": 1,
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "language_code": "en",
        "translation_text": "Synthetic translation.",
        "translation_version": "1.0",
        "source_id": "TEST-EN",
        "source_title": "Synthetic translation source",
        "scope": "Juz 30",
        "footnotes": None,

        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",

        "parent_verse_verified": 1,
        "parent_verse_status": "approved",
        "parent_source_verified": 1,
    }


def authorized():

    return build_authorized_quran_records(
        [verse()],
        [translation()],
    )


def test_valid_arabic_integrity():

    assert valid_arabic_integrity(verse())


def test_fully_authorized_records():

    records = authorized()

    assert set(records) == {
        ARABIC_ID,
        TRANSLATION_ID,
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("arabic_text", "Modified text"),
        ("arabic_text_sha256", None),
        ("arabic_text_sha256", "a" * 64),
        ("text_edition", ""),
        ("text_version", None),
        ("verse_id", "2:1"),
        ("surah_no", 79),
        ("ayah_no", 2),
        ("scope", "Other"),
        ("arabic_source_id", ""),
    ],
)
def test_invalid_arabic_integrity(field, value):

    row = verse()

    row[field] = value

    assert not valid_arabic_integrity(row)

    assert build_authorized_quran_records(
        [row],
        [translation()],
    ) == {}


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("source_verified", 0),
        ("content_review_status", "pending"),
    ],
)
def test_revoked_parent_blocks_translation(
    field, value
):

    row = verse()

    row[field] = value

    assert build_authorized_quran_records(
        [row],
        [translation()],
    ) == {}


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", 0),
        ("source_verified", 0),
        ("content_review_status", "pending"),
        ("parent_verse_verified", 0),
        ("parent_verse_status", "pending"),
        ("parent_source_verified", 0),
    ],
)
def test_revoked_translation_excluded(
    field, value
):

    row = translation()

    row[field] = value

    result = build_authorized_quran_records(
        [verse()],
        [row],
    )

    assert set(result) == {ARABIC_ID}


def test_exact_current_record_matches():

    records = authorized()

    row = records[ARABIC_ID]

    assert matches_authorized_record(
        ARABIC_ID,
        row["document"],
        row["metadata"],
        records,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("verified", 1),
        ("source_id", "OTHER-SOURCE"),
        ("content_review_status", "pending"),
        ("record_id", "OTHER-ID"),
        ("language_code", "ms"),
        ("text_edition", "Other edition"),
        ("arabic_text_sha256", "b" * 64),
    ],
)
def test_stale_metadata_rejected(
    field, value
):

    records = authorized()

    row = deepcopy(records[ARABIC_ID])

    row["metadata"][field] = value

    assert not matches_authorized_record(
        ARABIC_ID,
        row["document"],
        row["metadata"],
        records,
    )


def test_stale_document_rejected():

    records = authorized()

    assert not matches_authorized_record(
        ARABIC_ID,
        "Modified document",
        records[ARABIC_ID]["metadata"],
        records,
    )


def test_deleted_record_rejected():

    row = authorized()[ARABIC_ID]

    assert not matches_authorized_record(
        ARABIC_ID,
        row["document"],
        row["metadata"],
        {},
    )


def test_extra_metadata_rejected():

    records = authorized()

    row = deepcopy(records[ARABIC_ID])

    row["metadata"]["unexpected"] = True

    assert not matches_authorized_record(
        ARABIC_ID,
        row["document"],
        row["metadata"],
        records,
    )


def test_missing_metadata_rejected():

    records = authorized()

    row = deepcopy(records[ARABIC_ID])

    del row["metadata"]["source_id"]

    assert not matches_authorized_record(
        ARABIC_ID,
        row["document"],
        row["metadata"],
        records,
    )


def make_retriever(
    records=None,
    *,
    allow_unverified=False,
):

    rows = list(
        authorized().values()
        if records is None
        else records
    )

    collection = Mock()

    collection.count.return_value = len(rows)

    collection.query.return_value = {
        "ids": [[row["id"] for row in rows]],

        "documents": [[
            row["document"] for row in rows
        ]],

        "metadatas": [[
            row["metadata"] for row in rows
        ]],

        "distances": [[0.1 for row in rows]],
    }

    store = Mock()

    store.get_collection.return_value = collection

    model = Mock()

    model.encode_query.return_value = (
        np.ones(384, dtype=np.float32)
    )

    retriever = ChromaRetriever(
        allow_unverified=allow_unverified,
        embedding_model=model,
        store=store,
    )

    retriever._load_authorized_records = Mock(
        return_value=authorized()
    )

    return retriever, collection, model


def test_production_search_returns_current_records():

    retriever, _, _ = make_retriever()

    results = retriever.search(
        "Synthetic question",
        top_k=3,
    )

    assert len(results) == 2

    assert all(
        row["verified"] is True
        for row in results
    )


def test_production_search_rechecks_language():

    retriever, _, _ = make_retriever()

    results = retriever.search(
        "Synthetic question",
        language="en",
    )

    assert len(results) == 1
    assert results[0]["language"] == "en"


def test_search_excludes_stale_document():

    row = deepcopy(
        authorized()[ARABIC_ID]
    )

    row["document"] = "Stale document"

    retriever, _, _ = make_retriever(
        [row]
    )

    assert retriever.search(
        "Synthetic question"
    ) == []


def test_database_failure_skips_embedding():

    retriever, collection, model = (
        make_retriever()
    )

    retriever._load_authorized_records.side_effect = (
        RuntimeError("Synthetic database failure")
    )

    assert retriever.search(
        "Synthetic question"
    ) == []

    model.encode_query.assert_not_called()

    collection.query.assert_not_called()


def test_no_authorized_records_skips_embedding():

    retriever, collection, model = (
        make_retriever()
    )

    retriever._load_authorized_records.return_value = {}

    assert retriever.search(
        "Synthetic question"
    ) == []

    model.encode_query.assert_not_called()

    collection.query.assert_not_called()


def test_empty_collection_skips_database_and_embedding():

    retriever, collection, model = (
        make_retriever([])
    )

    assert retriever.search(
        "Synthetic question"
    ) == []

    retriever._load_authorized_records.assert_not_called()

    model.encode_query.assert_not_called()

    collection.query.assert_not_called()


def test_staging_search_returns_pending_records_for_review():

    row = deepcopy(
        authorized()[ARABIC_ID]
    )

    row["metadata"]["verified"] = False

    row["metadata"][
        "content_review_status"
    ] = "pending"

    retriever, _, _ = make_retriever(
        [row],
        allow_unverified=True,
    )

    result = retriever.search(
        "Synthetic question"
    )

    assert len(result) == 1

    assert result[0]["verified"] is False

    retriever._load_authorized_records.assert_not_called()


def make_arabic_lookup():

    retriever, collection, _ = (
        make_retriever()
    )

    row = deepcopy(
        authorized()[ARABIC_ID]
    )

    response = {
        "ids": [ARABIC_ID],
        "documents": [row["document"]],
        "metadatas": [row["metadata"]],
    }

    collection.get.return_value = response

    return retriever, collection, response


def test_current_arabic_companion_returned():

    retriever, _, _ = make_arabic_lookup()

    assert retriever.get_arabic_text(
        "78:1"
    ) == verse()["arabic_text"]


def test_revoked_arabic_companion_excluded():

    retriever, collection, _ = (
        make_arabic_lookup()
    )

    retriever._load_authorized_records.return_value = {}

    assert retriever.get_arabic_text(
        "78:1"
    ) is None

    collection.get.assert_not_called()


def test_stale_arabic_companion_excluded():

    retriever, _, response = (
        make_arabic_lookup()
    )

    response["documents"][0] = (
        "Modified text"
    )

    assert retriever.get_arabic_text(
        "78:1"
    ) is None


def test_arabic_authorization_failure():

    retriever, _, _ = make_arabic_lookup()

    retriever._load_authorized_records.side_effect = (
        RuntimeError("Synthetic failure")
    )

    assert retriever.get_arabic_text(
        "78:1"
    ) is None


def test_arabic_lookup_rejects_wrong_record_id():

    retriever, _, response = (
        make_arabic_lookup()
    )

    response["ids"][0] = "verse:78:2:ar"

    assert retriever.get_arabic_text(
        "78:1"
    ) is None


def test_incomplete_query_metadata_rejected():

    retriever, collection, _ = (
        make_retriever()
    )

    collection.query.return_value[
        "metadatas"
    ] = [[]]

    assert retriever.search(
        "Synthetic question"
    ) == []


def test_original_snapshot_not_modified():

    verses = [verse()]

    translations = [translation()]

    original = deepcopy(
        (verses, translations)
    )

    build_authorized_quran_records(
        verses,
        translations,
    )

    assert (verses, translations) == original
