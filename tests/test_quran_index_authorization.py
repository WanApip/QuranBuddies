from ai_engine.ingest_mysql import build_chroma_records


def arabic_row(**overrides):

    row = {
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "arabic_text": "Synthetic Arabic test content",
        "arabic_source_id": "TEST-AR",
        "text_edition": "test-edition",
        "text_version": "1",
        "arabic_text_sha256": "a" * 64,
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
        "scope": "Juz 30",
    }

    row.update(overrides)
    return row


def translation_row(**overrides):

    row = {
        "translation_id": 1,
        "verse_id": "78:1",
        "surah_no": 78,
        "ayah_no": 1,
        "language_code": "en",
        "translation_text": "Synthetic translation.",
        "source_id": "TEST-EN",
        "translation_version": "1",
        "verified": 1,
        "source_verified": 1,
        "content_review_status": "approved",
        "parent_verse_verified": 1,
        "parent_verse_status": "approved",
        "parent_source_verified": 1,
        "scope": "Juz 30",
    }

    row.update(overrides)
    return row


def arabic_eligible(**overrides):
    records = build_chroma_records(
        [arabic_row(**overrides)], []
    )
    return records[0]["verified_eligible"]


def translation_eligible(**overrides):
    records = build_chroma_records(
        [], [translation_row(**overrides)]
    )
    return records[0]["verified_eligible"]


def test_01_fully_approved_arabic():
    assert arabic_eligible() is True


def test_02_unverified_arabic_content():
    assert arabic_eligible(verified=0) is False


def test_03_pending_arabic_review():
    assert arabic_eligible(
        content_review_status="pending"
    ) is False


def test_04_unverified_arabic_source():
    assert arabic_eligible(
        source_verified=0
    ) is False


def test_05_missing_arabic_source_approval():
    assert arabic_eligible(
        source_verified=None
    ) is False


def test_06_fully_approved_translation():
    assert translation_eligible() is True


def test_07_unverified_translation_content():
    assert translation_eligible(
        verified=0
    ) is False


def test_08_pending_translation_review():
    assert translation_eligible(
        content_review_status="pending"
    ) is False


def test_09_unverified_translation_source():
    assert translation_eligible(
        source_verified=0
    ) is False


def test_10_unverified_parent_verse():
    assert translation_eligible(
        parent_verse_verified=0
    ) is False


def test_11_pending_parent_review():
    assert translation_eligible(
        parent_verse_status="pending"
    ) is False


def test_12_unverified_parent_source():
    assert translation_eligible(
        parent_source_verified=0
    ) is False
