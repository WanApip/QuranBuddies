
from pathlib import Path
import re


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = PROJECT_ROOT / "database" / "schema.sql"

EXPECTED_TABLES = {
    "sources",
    "surahs",
    "verses",
    "translations",
    "tajweed_rules",
    "tajweed_annotations",
    "stories",
    "story_verse_refs",
    "emotion_labels",
    "emotion_verse_mappings",
    "knowledge_records",
    "knowledge_record_verses",
}

REQUIRED_COLUMNS = {
    "sources": [
        "source_id", "title", "source_type", "publisher", "edition",
        "version", "publication_date", "license_info", "license_url",
        "attribution", "source_url", "manifest_json", "verified",
    ],
    "surahs": ["surah_no", "surah_name_ar", "ayah_count"],
    "verses": [
        "verse_id", "surah_no", "ayah_no", "arabic_text",
        "arabic_source_id", "text_edition", "text_version",
        "arabic_text_sha256", "content_review_status", "verified",
    ],
    "translations": [
        "translation_id", "verse_id", "language_code", "translation_text",
        "footnotes", "quranenc_record_id", "translator", "source_id",
        "translation_version", "content_review_status", "verified",
    ],
    "tajweed_annotations": [
        "annotation_id", "verse_id", "rule_id", "start_offset",
        "end_offset", "offset_unit", "text_edition", "reviewed_phrase",
        "verse_text_sha256", "source_id", "content_review_status", "verified",
    ],
    "stories": ["story_id", "source_id", "content_review_status", "verified"],
    "knowledge_records": [
        "record_id", "category", "snippet", "language_code", "source_id",
        "content_review_status", "verified",
    ],
}

def load_schema():
    assert SCHEMA_FILE.exists(), "schema.sql not found"
    return SCHEMA_FILE.read_text(encoding="utf-8")

def extract_table(schema, table_name):
    pattern = (
        rf"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+"
        rf"{re.escape(table_name)}\s*\((.*?)\)\s*ENGINE\s*="
    )
    match = re.search(pattern, schema, flags=re.IGNORECASE | re.DOTALL)
    assert match, f"Missing table: {table_name}"
    return match.group(1)

def test_all_expected_tables_exist():
    schema = load_schema()
    found_tables = set(re.findall(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)",
        schema,
        flags=re.IGNORECASE
    ))
    missing = EXPECTED_TABLES - found_tables
    assert not missing, f"Missing tables: {missing}"

def test_expected_table_count():
    schema = load_schema()
    found_tables = re.findall(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)",
        schema,
        flags=re.IGNORECASE
    )
    assert len(found_tables) == 12

def test_required_columns_exist():
    schema = load_schema()
    for table_name, columns in REQUIRED_COLUMNS.items():
        table_sql = extract_table(schema, table_name)
        for column in columns:
            pattern = rf"^\s*{re.escape(column)}\s+"
            assert re.search(
                pattern, table_sql, flags=re.IGNORECASE | re.MULTILINE
            ), f"Missing column {column} in {table_name}"

def test_database_selection():
    schema = load_schema()
    assert re.search(
        r"USE\s+quranbuddies_dev\s*;",
        schema,
        flags=re.IGNORECASE
    )

def test_verification_defaults_are_false():
    schema = load_schema()
    assert re.search(
        r"verified\s+BOOLEAN\s+NOT\s+NULL\s+DEFAULT\s+FALSE",
        schema,
        flags=re.IGNORECASE
    )

def test_translation_footnotes_are_nullable():
    table_sql = extract_table(load_schema(), "translations")
    assert re.search(
        r"footnotes\s+TEXT\s+NULL",
        table_sql,
        flags=re.IGNORECASE
    )

def test_malay_translation_version_can_be_null():
    table_sql = extract_table(load_schema(), "translations")
    assert re.search(
        r"translation_version\s+VARCHAR\(100\)\s+NULL",
        table_sql,
        flags=re.IGNORECASE
    )

def test_verse_hash_and_review_status_exist():
    table_sql = extract_table(load_schema(), "verses")
    assert "arabic_text_sha256" in table_sql
    assert "content_review_status" in table_sql

def test_annotation_span_and_integrity_fields_exist():
    table_sql = extract_table(load_schema(), "tajweed_annotations")
    for column in [
        "start_offset", "end_offset", "offset_unit",
        "reviewed_phrase", "verse_text_sha256"
    ]:
        assert column in table_sql

def test_source_provenance_fields_exist():
    table_sql = extract_table(load_schema(), "sources")
    for column in [
        "publisher", "edition", "version", "publication_date",
        "license_info", "license_url", "attribution", "manifest_json"
    ]:
        assert column in table_sql
