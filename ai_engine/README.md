# QuranBuddies AI Engine

The production AI engine provides bilingual Juz 30 retrieval and grounded
response generation. MySQL remains the source of truth; ChromaDB is a
rebuildable index.

## Production behavior

- User-facing retrieval reads the verified ChromaDB collection.
- RAG evidence is filtered against current MySQL authorization data.
- Responses abstain when approved evidence is unavailable.
- Imported content remains pending until it is reviewed and approved.
- Staging data is retained for ingestion and review, not user-facing searches.

## Core components

- `chroma_retriever.py` – verified semantic search and Arabic companion lookup.
- `chroma_knowledge_retriever.py` – category- and language-filtered evidence.
- `mysql_verse_service.py` – approved exact-verse and translation retrieval.
- `production_rag.py` – grounded chat orchestration.
- `prompt_builder.py` and `production_output_validator.py` – response
  constraints and validation.
- `ingest_mysql.py` – MySQL-to-Chroma synchronization.

## Local checks

From the project root:

```powershell
python -m pytest -q
python -m ai_engine.ingest_mysql --dry-run
```

The dry run reads MySQL and reports synchronization counts without writing
to ChromaDB.
