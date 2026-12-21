import hashlib
import json
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "database"))

from import_dataset import (  # noqa: E402
    DatasetReader,
    DatasetError,
    parse_verse_id,
    sha256_text,
)


def test_parse_verse_id():
    assert parse_verse_id("113:2") == (113, 2)


def test_parse_verse_id_rejects_invalid_reference():
    try:
        parse_verse_id("113-two")
    except DatasetError:
        pass
    else:
        raise AssertionError("Invalid verse ID should be rejected")


def test_sha256_uses_utf8_arabic_text():
    text = "عَمَّ يَتَسَآءَلُونَ"
    assert sha256_text(text) == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_dataset_reader_normalizes_windows_zip_paths(tmp_path):
    archive = tmp_path / "windows_paths.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(r"data\verses\sample.jsonl", '{"verse_id":"78:1"}\n')
    reader = DatasetReader(archive)
    try:
        text = reader.read_text("data/verses/sample.jsonl")
    finally:
        reader.close()
    assert json.loads(text.strip())["verse_id"] == "78:1"


def test_dataset_reader_reads_extracted_directory(tmp_path):
    target = tmp_path / "data" / "verses" / "sample.jsonl"
    target.parent.mkdir(parents=True)
    target.write_text('{"verse_id":"78:1"}\n', encoding="utf-8")
    reader = DatasetReader(tmp_path)
    try:
        text = reader.read_text("data/verses/sample.jsonl")
    finally:
        reader.close()
    assert json.loads(text.strip())["verse_id"] == "78:1"


def test_footnote_null_and_empty_are_distinct():
    null_value = json.loads('{"footnotes": null}')["footnotes"]
    empty_value = json.loads('{"footnotes": ""}')["footnotes"]
    assert null_value is None
    assert empty_value == ""
    assert null_value != empty_value


def test_migration_002_only_adds_scope_missing_from_live_schema():
    migration = (PROJECT_ROOT / "database" / "migrations" / "002_dataset_import_fields.sql").read_text(encoding="utf-8")
    assert "ADD COLUMN scope" in migration
    for already_present in (
        "ADD COLUMN publisher",
        "ADD COLUMN edition",
        "ADD COLUMN manifest_json",
        "ADD COLUMN ayah_count",
        "ADD COLUMN text_version",
        "ADD COLUMN arabic_text_sha256",
        "ADD COLUMN footnotes",
        "ADD COLUMN translator",
        "ADD COLUMN quranenc_record_id",
    ):
        assert already_present not in migration
