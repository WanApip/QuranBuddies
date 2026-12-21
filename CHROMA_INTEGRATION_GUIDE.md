# QuranBuddies – Daniel's ChromaDB Integration

## Scope

This patch adds Daniel-owned ChromaDB infrastructure around Afif's existing
`E5EmbeddingModel`. It does not replace or edit:

- `ai_engine/embeddings.py`
- `ai_engine/semantic_retriever.py`
- `ai_engine/tfidf_retriever.py`
- `ai_engine/README.md`

MySQL remains the source of truth. ChromaDB is a rebuildable vector index.

## New files

- `ai_engine/chroma_store.py` – persistent collections and safe batch upserts.
- `ai_engine/ingest_mysql.py` – reads Juz 30 content from MySQL and indexes it.
- `ai_engine/chroma_retriever.py` – semantic search using Afif's E5 model.
- `tests/test_chroma_integration.py` – offline unit/integration-contract tests.

## Collections

- `quranbuddies_juz30_staging`: all imported Juz 30 Arabic, Malay and English
  text, including pending records. This collection is retained for controlled
  ingestion and review; user-facing endpoints do not search it.
- `quranbuddies_juz30_verified`: records where `verified = 1` AND
  `content_review_status` is `approved` or `verified`.

The application retriever searches only the verified collection. Pending
records remain unavailable to user-facing search until approved.

The current Danish import has 564 pending Arabic verses and 1,128 pending
translations. Therefore the expected initial index is 1,692 staging documents
and zero verified documents.

## Persistent storage

Default path:

    storage/chroma/

Override with the environment variable `CHROMA_PERSIST_DIR`.

Do not commit the persistent Chroma database to source control. Add this path
to the root `.gitignore`:

    storage/chroma/

## Step 1 – Install the patch

Extract the patch ZIP into the existing QuranBuddies project root, preserving
the `ai_engine/` and `tests/` folder structure. The patch only adds files.

Do not replace Afif's existing Python files.

## Step 2 – Run tests

From the project root with `.venv` activated:

    python -m pytest -q

The new Chroma integration tests use fake storage and embedding objects, so
they do not download the model or write to your actual Chroma database.

## Step 3 – Run the MySQL read-only dry run

    python -m ai_engine.ingest_mysql --dry-run

Expected counts for the current imported dataset:

    MySQL Juz 30 Arabic verses: 564
    MySQL Juz 30 translations: 1128
    Total Chroma documents: 1692
    Eligible verified documents: 0
    Pending/unapproved documents: 1692

Dry-run reads MySQL but does not load E5 or write to ChromaDB.

## Step 4 – Apply the initial Chroma ingestion

Only after the tests and dry-run counts match:

    python -m ai_engine.ingest_mysql --apply

The first run of E5 may download `intfloat/multilingual-e5-small` from
Hugging Face. Keep the machine online during that first model download.

Expected initial result:

    staging upserted: 1692
    verified upserted: 0
    staging collection: 1692
    verified collection: 0

Chroma IDs are deterministic. Re-running ingestion upserts the same IDs rather
than creating duplicate records.

The verified collection is reconciled against the current MySQL approved set
on each apply. This removes records from that collection if they are no longer
both verified and approved. Staging stale-record deletion is optional:

    python -m ai_engine.ingest_mysql --apply --prune-stale

Use `--prune-stale` only when the MySQL Juz 30 snapshot is the complete
authoritative scope to be mirrored.

## Step 5 – Production retrieval smoke test

After a successful ingestion, run:

    python -c "from ai_engine.chroma_retriever import ChromaRetriever; r=ChromaRetriever(); print(r.search('What is the meaning of the opening of Surah An-Naba?', top_k=3))"

This reads only the verified collection and returns no pending content.
Results become available after the corresponding MySQL records are formally
reviewed, approved, and marked verified.

## Metadata retained in Chroma

The index stores record type, verse ID, Surah/Ayah numbers, language,
source ID/title/publisher/URL/attribution, verification status, review status,
Juz scope, and relevant edition/version fields. Translation records also retain
translator, QuranEnc record ID, translation version and footnote metadata.

Footnote SQL NULL and empty-string values are distinguished using
`footnotes_is_null`.

## Operational notes

- Keep Afif's E5 query/document prefixes unchanged (`query:` and `passage:`).
- Do not independently generate embeddings with a different model.
- Do not put pending content into the verified collection.
- Do not mark content verified as part of ingestion.
- MySQL is authoritative; ChromaDB can be rebuilt from MySQL.
- User-facing retrieval uses the verified collection only.
