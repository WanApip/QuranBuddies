"""Validate and import Danish's Phase 2 Juz 30 dataset into MySQL.

The default mode is a read-only dry run. Use --apply only after applying
migration 002 and confirming the target database in the project's .env file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_COUNTS = {
    "sources": 3,
    "surahs": 37,
    "verses": 564,
    "malay_translations": 564,
    "english_translations": 564,
    "combined": 564,
}


class DatasetError(ValueError):
    """Raised when the supplied dataset is incomplete or inconsistent."""


class ImportConflict(RuntimeError):
    """Raised when a database record exists but differs from the input."""


class DatasetReader:
    """Read dataset files from an extracted directory or a ZIP archive.

    ZIP member names are normalized because the supplied Windows archive uses
    backslashes as path separators.
    """

    def __init__(self, source: str | Path):
        self.source = Path(source)
        self._zip: zipfile.ZipFile | None = None
        self._zip_names: dict[str, str] = {}
        if self.source.is_dir():
            self.kind = "directory"
        elif self.source.is_file() and self.source.suffix.lower() == ".zip":
            self.kind = "zip"
            self._zip = zipfile.ZipFile(self.source, "r")
            for member in self._zip.namelist():
                normalized = member.replace("\\", "/").lstrip("./")
                self._zip_names[normalized] = member
        else:
            raise DatasetError(
                f"Dataset must be an extracted directory or ZIP file: {self.source}"
            )

    def read_bytes(self, relative_path: str) -> bytes:
        normalized = relative_path.replace("\\", "/").lstrip("./")
        if self.kind == "directory":
            path = self.source.joinpath(*normalized.split("/"))
            if not path.is_file():
                raise DatasetError(f"Required dataset file not found: {path}")
            return path.read_bytes()
        assert self._zip is not None
        member = self._zip_names.get(normalized)
        if member is None:
            raise DatasetError(f"Required dataset file not found in ZIP: {normalized}")
        return self._zip.read(member)

    def read_text(self, relative_path: str) -> str:
        try:
            return self.read_bytes(relative_path).decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DatasetError(f"File is not valid UTF-8: {relative_path}") from exc

    def close(self) -> None:
        if self._zip is not None:
            self._zip.close()


@dataclass
class DatasetBundle:
    sources: list[dict[str, Any]]
    manifests: dict[str, dict[str, Any]]
    surahs: list[dict[str, Any]]
    verses: list[dict[str, Any]]
    malay: list[dict[str, Any]]
    english: list[dict[str, Any]]
    combined: list[dict[str, Any]]


def read_jsonl(reader: DatasetReader, relative_path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(reader.read_text(relative_path).splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DatasetError(
                f"Invalid JSON in {relative_path}, line {line_number}: {exc}"
            ) from exc
        if not isinstance(item, dict):
            raise DatasetError(
                f"Expected a JSON object in {relative_path}, line {line_number}"
            )
        rows.append(item)
    return rows


def read_json(reader: DatasetReader, relative_path: str) -> dict[str, Any]:
    try:
        value = json.loads(reader.read_text(relative_path))
    except json.JSONDecodeError as exc:
        raise DatasetError(f"Invalid JSON file {relative_path}: {exc}") from exc
    if not isinstance(value, dict):
        raise DatasetError(f"Expected a JSON object in {relative_path}")
    return value


def require_fields(record: dict[str, Any], fields: Iterable[str], label: str) -> None:
    missing = [field for field in fields if field not in record]
    if missing:
        raise DatasetError(f"{label} is missing required fields: {', '.join(missing)}")


def unique_index(rows: list[dict[str, Any]], key: str, label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        value = str(row.get(key, ""))
        if not value:
            raise DatasetError(f"{label} has an empty {key}")
        if value in result:
            raise DatasetError(f"Duplicate {key} in {label}: {value}")
        result[value] = row
    return result


def parse_verse_id(verse_id: str) -> tuple[int, int]:
    try:
        left, right = verse_id.split(":", 1)
        surah_no, ayah_no = int(left), int(right)
    except (AttributeError, ValueError) as exc:
        raise DatasetError(f"Invalid verse_id: {verse_id!r}; expected 'surah:ayah'") from exc
    if surah_no < 1 or ayah_no < 1:
        raise DatasetError(f"Invalid verse reference: {verse_id}")
    return surah_no, ayah_no


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_bundle(dataset_source: str | Path) -> DatasetBundle:
    reader = DatasetReader(dataset_source)
    try:
        sources = read_jsonl(reader, "metadata/sources/sources.jsonl")
        surahs = read_jsonl(reader, "data/verses/surahs.jsonl")
        verses = read_jsonl(reader, "data/verses/verses.jsonl")
        malay = read_jsonl(reader, "data/translations/malay_translations.jsonl")
        english = read_jsonl(reader, "data/translations/english_translations.jsonl")
        combined = read_jsonl(reader, "data/translations/quran_juz30_multilingual.jsonl")

        manifests: dict[str, dict[str, Any]] = {}
        for path in (
            "metadata/sources/arabic_source_manifest.json",
            "metadata/sources/malay_source_manifest.json",
            "metadata/sources/english_source_manifest.json",
        ):
            manifest = read_json(reader, path)
            source_id = manifest.get("source_id")
            if not source_id:
                raise DatasetError(f"Manifest has no source_id: {path}")
            if source_id in manifests:
                raise DatasetError(f"Duplicate source manifest: {source_id}")
            manifests[source_id] = manifest

        return DatasetBundle(sources, manifests, surahs, verses, malay, english, combined)
    finally:
        reader.close()


def validate_bundle(bundle: DatasetBundle, strict_counts: bool = True) -> dict[str, int]:
    counts = {
        "sources": len(bundle.sources),
        "surahs": len(bundle.surahs),
        "verses": len(bundle.verses),
        "malay_translations": len(bundle.malay),
        "english_translations": len(bundle.english),
        "combined": len(bundle.combined),
    }
    if strict_counts:
        for name, expected in EXPECTED_COUNTS.items():
            if counts[name] != expected:
                raise DatasetError(
                    f"Unexpected {name} count: expected {expected}, found {counts[name]}"
                )

    source_index = unique_index(bundle.sources, "source_id", "sources")
    surah_index = {int(row["surah_no"]): row for row in bundle.surahs}
    if len(surah_index) != len(bundle.surahs):
        raise DatasetError("Duplicate surah_no in surahs.jsonl")
    if set(source_index) != set(bundle.manifests):
        raise DatasetError(
            "Source register and source manifests do not match: "
            f"register={sorted(source_index)}, manifests={sorted(bundle.manifests)}"
        )

    for source_id, source in source_index.items():
        require_fields(
            source,
            ["source_id", "source_name", "source_type", "publisher", "source_url",
             "edition", "version", "release_date", "license_name", "license_url",
             "attribution_text"],
            f"Source {source_id}",
        )
        if source_id not in bundle.manifests:
            raise DatasetError(f"Missing source manifest for {source_id}")

    verse_index = unique_index(bundle.verses, "verse_id", "verses")
    combined_index = unique_index(bundle.combined, "verse_id", "combined records")
    if set(verse_index) != set(combined_index):
        raise DatasetError("Verse IDs differ between verses.jsonl and combined JSONL")

    surah_verse_counts: dict[int, int] = {}
    for verse_id, verse in verse_index.items():
        require_fields(
            verse,
            ["verse_id", "surah_no", "ayah_no", "arabic_text", "arabic_text_edition",
             "arabic_text_version", "arabic_text_sha256", "source_id", "verified"],
            f"Verse {verse_id}",
        )
        surah_no, ayah_no = parse_verse_id(verse_id)
        if int(verse["surah_no"]) != surah_no or int(verse["ayah_no"]) != ayah_no:
            raise DatasetError(f"Verse ID does not match surah_no/ayah_no: {verse_id}")
        if surah_no not in surah_index:
            raise DatasetError(f"Verse references missing Surah {surah_no}: {verse_id}")
        if verse["source_id"] not in source_index:
            raise DatasetError(f"Unknown Arabic source ID in {verse_id}: {verse['source_id']}")
        if not isinstance(verse["arabic_text"], str) or not verse["arabic_text"]:
            raise DatasetError(f"Empty Arabic text: {verse_id}")
        calculated_hash = sha256_text(verse["arabic_text"])
        if calculated_hash.lower() != str(verse["arabic_text_sha256"]).lower():
            raise DatasetError(f"Arabic SHA-256 mismatch: {verse_id}")
        if verse["verified"] is not False:
            raise DatasetError(f"Phase 2 verse must remain unverified: {verse_id}")
        surah_verse_counts[surah_no] = surah_verse_counts.get(surah_no, 0) + 1

        merged = combined_index[verse_id]
        for verse_field in ("surah_no", "ayah_no", "arabic_text", "arabic_text_edition",
                            "arabic_text_version", "arabic_text_sha256", "arabic_source_id"):
            source_field = "source_id" if verse_field == "arabic_source_id" else verse_field
            if merged.get(verse_field) != verse.get(source_field):
                raise DatasetError(f"Combined dataset mismatch for {verse_id}: {verse_field}")
        if merged.get("content_review_status") != "pending" or merged.get("verified") is not False:
            raise DatasetError(f"Combined record is not in pending/unverified state: {verse_id}")
        if merged.get("scope") != "Juz 30":
            raise DatasetError(f"Unexpected scope for {verse_id}: {merged.get('scope')!r}")

    for surah_no, surah in surah_index.items():
        require_fields(surah, ["surah_no", "name_arabic", "ayah_count"], f"Surah {surah_no}")
        actual = surah_verse_counts.get(surah_no, 0)
        if int(surah["ayah_count"]) != actual:
            raise DatasetError(
                f"Ayah count mismatch for Surah {surah_no}: file={surah['ayah_count']}, verses={actual}"
            )

    def validate_translations(rows: list[dict[str, Any]], language: str, combined_field: str,
                              footnotes_field: str, translator_field: str,
                              quranenc_field: str, source_field: str) -> None:
        label = f"{language} translations"
        translation_index = unique_index(rows, "verse_id", label)
        if set(translation_index) != set(verse_index):
            raise DatasetError(f"{label} verse IDs do not exactly match the Arabic dataset")
        for verse_id, row in translation_index.items():
            require_fields(
                row,
                ["verse_id", "language", "translation_text", "footnotes",
                 "quranenc_record_id", "translator", "source_id", "verified"],
                f"{label} {verse_id}",
            )
            if row["language"] != language:
                raise DatasetError(f"Wrong language code in {label}: {verse_id}")
            if not isinstance(row["translation_text"], str) or not row["translation_text"]:
                raise DatasetError(f"Empty translation text in {label}: {verse_id}")
            if row["footnotes"] is not None and not isinstance(row["footnotes"], str):
                raise DatasetError(f"Footnotes must be a string or null: {language} {verse_id}")
            if row["source_id"] not in source_index:
                raise DatasetError(f"Unknown translation source in {label}: {verse_id}")
            if row["verified"] is not False:
                raise DatasetError(f"Phase 2 translation must remain unverified: {language} {verse_id}")
            merged = combined_index[verse_id]
            if row["translation_text"] != merged.get(combined_field):
                raise DatasetError(f"Combined translation mismatch: {language} {verse_id}")
            if row["footnotes"] != merged.get(footnotes_field):
                raise DatasetError(f"Combined footnote mismatch: {language} {verse_id}")
            if row["translator"] != merged.get(translator_field):
                raise DatasetError(f"Combined translator mismatch: {language} {verse_id}")
            if str(row["quranenc_record_id"]) != str(merged.get(quranenc_field)):
                raise DatasetError(f"Combined external record ID mismatch: {language} {verse_id}")
            if row["source_id"] != merged.get(source_field):
                raise DatasetError(f"Combined source ID mismatch: {language} {verse_id}")

    validate_translations(bundle.malay, "ms", "malay_translation", "malay_footnotes",
                          "malay_translator", "malay_quranenc_record_id", "malay_source_id")
    validate_translations(bundle.english, "en", "english_translation", "english_footnotes",
                          "english_translator", "english_quranenc_record_id", "english_source_id")

    return counts


def build_import_rows(bundle: DatasetBundle) -> dict[str, list[dict[str, Any]]]:
    """Map the supplied Phase 2 JSONL records into the existing MySQL tables."""
    manifests = bundle.manifests
    sources: list[dict[str, Any]] = []
    for source in bundle.sources:
        manifest = manifests[source["source_id"]]
        sources.append({
            "source_id": source["source_id"],
            "title": source["source_name"],
            "source_type": source["source_type"],
            "version": source.get("version"),
            "publication_date": source.get("release_date"),
            "license_info": source.get("license_name"),
            "attribution": source.get("attribution_text"),
            "source_url": source.get("source_url"),
            "publisher": source.get("publisher"),
            "edition": source.get("edition"),
            "license_url": source.get("license_url"),
            "manifest_json": json.dumps(manifest, ensure_ascii=False, sort_keys=True),
            "verified": bool(manifest.get("verified", False)),
        })

    surahs = [{
        "surah_no": int(row["surah_no"]),
        "surah_name_ar": row["name_arabic"],
        "surah_name_en": None,
        "surah_name_ms": None,
        "ayah_count": int(row["ayah_count"]),
    } for row in bundle.surahs]

    combined_index = {row["verse_id"]: row for row in bundle.combined}
    verses: list[dict[str, Any]] = []
    for row in bundle.verses:
        merged = combined_index[row["verse_id"]]
        verses.append({
            "verse_id": row["verse_id"],
            "surah_no": int(row["surah_no"]),
            "ayah_no": int(row["ayah_no"]),
            "arabic_text": row["arabic_text"],
            "arabic_source_id": row["source_id"],
            "text_edition": row["arabic_text_edition"],
            "text_version": row["arabic_text_version"],
            "arabic_text_sha256": row["arabic_text_sha256"],
            "scope": merged["scope"],
            "content_review_status": merged["content_review_status"],
            "verified": bool(row["verified"]),
        })

    translations: list[dict[str, Any]] = []
    for language_rows in (bundle.malay, bundle.english):
        for row in language_rows:
            source = next(s for s in bundle.sources if s["source_id"] == row["source_id"])
            status = combined_index[row["verse_id"]]["content_review_status"]
            translations.append({
                "verse_id": row["verse_id"],
                "language_code": row["language"],
                "translation_text": row["translation_text"],
                "source_id": row["source_id"],
                # The Malay source version is explicitly unconfirmed in v3.
                # Keep the unresolved version as an empty DB value; source.version remains NULL.
                "translation_version": source.get("version") or "",
                # Preserve None separately from an empty string exactly as delivered.
                "footnotes": row["footnotes"],
                "translator": row["translator"],
                "quranenc_record_id": str(row["quranenc_record_id"]),
                "content_review_status": status,
                "verified": bool(row["verified"]),
            })

    return {"sources": sources, "surahs": surahs, "verses": verses, "translations": translations}


def _normalize_db(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8")
    return value


def _connect_from_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(PROJECT_ROOT / ".env")
    except ImportError:
        pass
    try:
        import mysql.connector
    except ImportError as exc:
        raise RuntimeError(
            "mysql-connector-python is required for --apply. Activate the project .venv and install it."
        ) from exc
    database = os.getenv("DB_NAME", "quranbuddies_dev")
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=database,
        connection_timeout=5,
        charset="utf8mb4",
        use_unicode=True,
    )


def _assert_columns(cursor, table: str, required: set[str]) -> None:
    cursor.execute(f"SHOW COLUMNS FROM `{table}`")
    found = {row["Field"] for row in cursor.fetchall()}
    missing = required - found
    if missing:
        raise RuntimeError(
            f"Table {table} is missing columns {sorted(missing)}. Apply migration 002 first."
        )


def _insert_or_skip(cursor, table: str, row: dict[str, Any], key_columns: list[str],
                    compare_columns: list[str]) -> str:
    where = " AND ".join(f"`{column}` = %s" for column in key_columns)
    cursor.execute(
        f"SELECT {', '.join(f'`{c}`' for c in compare_columns)} "
        f"FROM `{table}` WHERE {where} LIMIT 1",
        tuple(row[c] for c in key_columns),
    )
    existing = cursor.fetchone()
    if existing is not None:
        differences = []
        for column in compare_columns:
            current = _normalize_db(existing[column])
            incoming = _normalize_db(row.get(column))
            if column == "manifest_json" and isinstance(current, str):
                try:
                    current = json.loads(current)
                    incoming = json.loads(incoming) if isinstance(incoming, str) else incoming
                except (json.JSONDecodeError, TypeError):
                    pass
            if column == "verified":
                current, incoming = bool(current), bool(incoming)
            if current != incoming:
                differences.append(column)
        if differences:
            key_text = ", ".join(f"{k}={row[k]!r}" for k in key_columns)
            raise ImportConflict(
                f"Existing {table} record conflicts ({key_text}); differing fields: {', '.join(differences)}. "
                "No records were committed. Review the existing row; importer will not overwrite it."
            )
        return "skipped"

    columns = list(row)
    placeholders = ", ".join(["%s"] * len(columns))
    sql = f"INSERT INTO `{table}` ({', '.join(f'`{c}`' for c in columns)}) VALUES ({placeholders})"
    cursor.execute(sql, tuple(row[column] for column in columns))
    return "inserted"


def apply_import(rows: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, int]]:
    connection = _connect_from_env()
    cursor = connection.cursor(dictionary=True)
    result: dict[str, dict[str, int]] = {}
    table_config = [
        ("sources", ["source_id"], list(rows["sources"][0])),
        # The Phase 2 Surah file only supplies the Arabic name and ayah count.
        # Do not treat separately maintained English/Malay names as conflicts.
        ("surahs", ["surah_no"], ["surah_no", "surah_name_ar", "ayah_count"]),
        ("verses", ["verse_id"], list(rows["verses"][0])),
        ("translations", ["verse_id", "language_code", "source_id", "translation_version"], list(rows["translations"][0])),
    ]
    try:
        required_columns = {
            "sources": {"source_id", "title", "source_type", "version", "publication_date", "license_info", "attribution", "source_url", "publisher", "edition", "license_url", "manifest_json", "verified"},
            "surahs": {"surah_no", "surah_name_ar", "surah_name_en", "surah_name_ms", "ayah_count"},
            "verses": {"verse_id", "surah_no", "ayah_no", "arabic_text", "arabic_source_id", "text_edition", "text_version", "arabic_text_sha256", "scope", "content_review_status", "verified"},
            "translations": {"translation_id", "verse_id", "language_code", "translation_text", "source_id", "translation_version", "footnotes", "translator", "quranenc_record_id", "content_review_status", "verified"},
        }
        for table, required in required_columns.items():
            _assert_columns(cursor, table, required)

        for table, key_columns, compare_columns in table_config:
            result[table] = {"inserted": 0, "skipped": 0}
            for row in rows[table]:
                action = _insert_or_skip(cursor, table, row, key_columns, compare_columns)
                result[table][action] += 1

        connection.commit()
        return result
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate/import Danish Phase 2 Juz 30 dataset")
    parser.add_argument("--dataset", required=True, help="Path to extracted v3 dataset folder or ZIP")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Validate only (default)")
    mode.add_argument("--apply", action="store_true", help="Import validated records into MySQL")
    parser.add_argument("--allow-nonstandard-counts", action="store_true",
                        help="Do not enforce the documented 3/37/564 record counts")
    args = parser.parse_args(argv)

    try:
        bundle = load_bundle(args.dataset)
        counts = validate_bundle(bundle, strict_counts=not args.allow_nonstandard_counts)
        rows = build_import_rows(bundle)
        print("=" * 64)
        print("QURANBUDDIES – DANISH PHASE 2 DATASET IMPORT")
        print("=" * 64)
        print(f"Dataset: {args.dataset}")
        print("Validation: PASSED")
        print("\nValidated input records:")
        for name, count in counts.items():
            print(f"  {name:22} {count:>5}")
        print("\nPlanned MySQL rows:")
        for name, records in rows.items():
            print(f"  {name:22} {len(records):>5}")
        print("\nData preservation:")
        print("  Arabic text and SHA-256: preserved and checked")
        print("  Malay/English footnotes: preserved (NULL remains NULL; empty remains empty)")
        print("  Translator and QuranEnc record IDs: preserved")
        print("  Source manifests and verification flags: preserved")
        print("  Content status: pending; verified remains false")
        if args.apply:
            result = apply_import(rows)
            print("\nMySQL import committed:")
            for table, counts_by_action in result.items():
                print(f"  {table:22} inserted={counts_by_action['inserted']}, skipped={counts_by_action['skipped']}")
        else:
            print("\nDRY RUN ONLY – no MySQL connection or database changes were made.")
            print("Apply migration 002 first, then rerun with --apply when ready.")
        return 0
    except (DatasetError, ImportConflict, RuntimeError, OSError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
