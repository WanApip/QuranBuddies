# Daniel – Dataset Importer Setup Guide

**Project:** QuranBuddies / CSC649 Group 5A  
**Dataset:** Danish Phase 2 Revision 2 (`QuranBuddies_Danish_Phase2_Handoff_v3.zip`)  
**Current implementation:** Read-only validation and controlled MySQL import

## 1. What is included

- `database/import_dataset.py` – reads an extracted dataset directory or the ZIP directly, validates it, maps it to the existing MySQL tables, and supports dry-run/apply modes.
- `database/migrations/002_dataset_import_fields.sql` – adds only `verses.scope`, the one required column missing from Daniel's live database.
- `database/schema.sql` – consolidated schema for a fresh database, including the new dataset fields.
- `tests/test_dataset_importer.py` – importer utility tests.
- `tests/test_schema_draft.py` – updated schema structure tests.

The original migration `001_initial_schema.sql` and the original Danish ZIP are not modified.

## 2. Dataset mapping

The importer reads these files from the v3 ZIP or extracted dataset root:

- `metadata/sources/sources.jsonl`
- `metadata/sources/arabic_source_manifest.json`
- `metadata/sources/malay_source_manifest.json`
- `metadata/sources/english_source_manifest.json`
- `data/verses/surahs.jsonl`
- `data/verses/verses.jsonl`
- `data/translations/malay_translations.jsonl`
- `data/translations/english_translations.jsonl`
- `data/translations/quran_juz30_multilingual.jsonl` (alignment cross-check only)

Expected MySQL inserts:

| Table | Rows |
|---|---:|
| `sources` | 3 |
| `surahs` | 37 |
| `verses` | 564 |
| `translations` | 1,128 |

The combined multilingual JSONL is not inserted as duplicate verse/translation rows. It is used to cross-check Arabic text, translations, footnotes, source IDs, translator names and record IDs.

## 3. What the importer validates

- Expected Phase 2 record counts.
- Unique source, Surah and verse IDs.
- `verse_id` agrees with `surah_no` and `ayah_no`.
- Every verse and translation references a known source.
- Arabic UTF-8 SHA-256 hashes match the supplied Arabic text.
- Surah ayah counts match the verse file.
- Individual Malay and English records match the combined file.
- `null` footnotes remain SQL `NULL`; empty strings remain empty strings.
- All Phase 2 records remain `verified = false` and content review remains `pending`.

The importer never changes religious/content verification to approved.

## 4. Install the patch into your existing project

1. Make a backup copy of your current `QuranBuddies` project folder.
2. Extract the patch ZIP into the existing project root (the folder containing `backend`, `database`, `tests` and `ai_engine`).
3. Allow the following existing files to be replaced:
   - `database/schema.sql`
   - `tests/test_schema_draft.py`
4. The patch adds:
   - `database/import_dataset.py`
   - `database/migrations/002_dataset_import_fields.sql`
   - `tests/test_dataset_importer.py`
   - `DATASET_IMPORTER_GUIDE.md`

Do not overwrite `database/migrations/001_initial_schema.sql` or any `.env` file.

## 5. Activate the existing virtual environment

Open PowerShell in your QuranBuddies project root:

```powershell
.\.venv\Scripts\Activate.ps1
```

Confirm the project interpreter:

```powershell
python -c "import sys; print(sys.executable)"
```

The path should contain `QuranBuddies\.venv\Scripts\python.exe`.

## 6. Run the tests

```powershell
python -m pytest -q
```

The patch was tested in an isolated review environment with 12 passing tests. Run the same command on your Windows project after copying the patch.

## 7. Run the dataset dry-run (no MySQL changes)

Keep the original v3 ZIP somewhere accessible, for example in Downloads:

```powershell
python database/import_dataset.py --dataset "$HOME\Downloads\QuranBuddies_Danish_Phase2_Handoff_v3.zip" --dry-run
```

If the ZIP is in another folder, replace the path with its actual location. The importer can also read an extracted dataset folder.

Expected summary:

```text
Validation: PASSED
sources                   3
surahs                   37
verses                  564
malay_translations      564
english_translations    564
combined                564

Planned MySQL rows:
sources                   3
surahs                   37
verses                  564
translations           1128

DRY RUN ONLY – no MySQL connection or database changes were made.
```

Do not use `--apply` yet. First send Daniel's dry-run output for review and confirm the target database and migration state.

## 8. Database migration – do not apply until database state is checked

The existing migration runner applies pending files in `database/migrations/` in filename order. Migration `002_dataset_import_fields.sql` assumes migration `001_initial_schema.sql` has already created the original 12 tables.

The migration runner connects to the database named by `DB_NAME` in `.env`. The target database must already exist. Before applying anything, inspect:

```sql
SHOW DATABASES LIKE 'quranbuddies_dev';
```

Then check the migration history and table structure. Do not drop, recreate or overwrite existing databases.

Daniel confirmed migration 001 is recorded and the live schema already has publisher, edition, manifest_json, ayah_count, text_version, arabic_text_sha256, footnotes, translator and quranenc_record_id. Migration 002 therefore adds only `verses.scope`. After taking a backup, run the migration runner. Do not run `python database/migrate.py --apply` until that review is complete.

## 9. MySQL import – do not apply until migration 002 is confirmed

Once migration 002 has been successfully applied and the required columns are present, the importer can be run with:

```powershell
python database/import_dataset.py --dataset "$HOME\Downloads\QuranBuddies_Danish_Phase2_Handoff_v3.zip" --apply
```

The import is transactional. Existing records are skipped only when their mapped values match. If an existing record differs, the importer raises a conflict and rolls back rather than silently overwriting it.

## 10. Important source and content status rules

- Malay source version and release date remain unconfirmed in Danish's v3 documentation. The source `version` and `publication_date` are therefore retained as SQL `NULL`.
- The source manifest is stored as JSON in `sources.manifest_json`; its `verified` flag is preserved in the existing `sources.verified` column.
- Translation `footnotes` preserve the original distinction between `null` and `""`.
- Translator and QuranEnc external record IDs are retained.
- Verse and translation content remains `verified = false` and `content_review_status = 'pending'`.
- Technical dataset QA does not mean religious/content verification is complete.

## 11. Scope limitation

This importer handles only the Phase 2 source register, Surahs, Arabic verses and Malay/English translations. The v3 README reserves Tajweed, stories, emotions and gold-test directories for later work; this importer does not invent or import those feature datasets.

## 12. What has not yet been tested

The importer validation and dry-run were executed against the actual v3 ZIP. The 12 Python tests passed. A live MySQL import has **not** been executed as part of this patch because Daniel's local MySQL credentials and database state are not available in the review environment.
