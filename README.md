# QuranBuddies

**A Web-Based Juz 30 Learning Chatbot Using LLM and Retrieval-Augmented Generation (RAG)**

CSC649 – Special Topic in Computer Science  
Universiti Teknologi MARA (UiTM) | Group 5A – QuranBuddies / Payis Studio

## Overview

QuranBuddies is a bilingual Quranic learning prototype designed for English and Bahasa Melayu users. It focuses on Juz 30 (Surahs 78–114) and combines structured Quranic resources with semantic retrieval, context-aware emotion filtering and evidence-grounded LLM responses.

Rather than relying on a language model to reproduce Quranic text, the system retrieves exact text and translations from structured records. When a question requires an explanation, the system supplies selected evidence to the LLM, validates its output and displays supporting source references where available.

## Project Objectives

1. Develop a bilingual Juz 30 learning chatbot for Tajweed, Quranic stories and emotion-based verse recommendations.
2. Implement an evidence-grounded LLM using Retrieval-Augmented Generation (RAG).
3. Evaluate retrieval performance, response generation and functionality through comparative experiments.

## Key Features

| Feature | Description |
| --- | --- |
| Read | Explore Arabic Quranic text across all 37 surahs of Juz 30. |
| Translation | Retrieve available English and Bahasa Melayu translations. |
| Tajwid | Learn selected Tajweed rules and verse-specific annotations. |
| Stories | Explore selected Quranic stories and lessons linked to supporting verses. |
| Feelings | Retrieve relevant verse recommendations for sadness, fear, worry and happiness. |
| Buddy chatbot | Ask bilingual questions and inspect supporting sources when evidence is available. |
| Evidence controls | Restrict retrieved evidence, validate generated references and provide a controlled fallback for unsupported requests. |

## System Architecture

```mermaid
flowchart TD
    U[Web interface and Buddy chatbot] --> F[Flask backend]
    F --> Q[Query processing and routing]
    Q --> M[MySQL: structured Quranic records]
    Q --> V[Multilingual E5 and ChromaDB: semantic retrieval]
    M --> A[Evidence eligibility checks]
    V --> A
    A --> D[Direct response: exact text or translation]
    A --> P[RAG prompt with eligible evidence]
    P --> L[DeepSeek LLM]
    L --> O[Output and reference validation]
    O --> R[Answer and source references or fallback]
    D --> R
```

The emotion-based retrieval pipeline applies rule-based bilingual emotion identification, emotion metadata filtering and contextual eligibility rules. The additional contextual checks aim to distinguish suitable evidence from other records that share the same emotion label.

## Technology Stack

| Component | Technology |
| --- | --- |
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Flask |
| Structured database | MySQL |
| Vector database | ChromaDB |
| Embedding model | `intfloat/multilingual-e5-small` (384-dimensional vectors) |
| LLM | DeepSeek Flash via API |
| Development tools | VS Code, MySQL Workbench |
| Evaluation | Controlled retrieval comparisons, live integration tests and automated regression checks |

## Project Structure

The integrated project is organised around these components. A source-only GitHub release may omit local runtime artifacts and data archives.

```text
QuranBuddies/
├── ai_engine/            # Retrieval, routing, RAG and output validation
├── backend/              # Flask application and database integration
├── frontend/             # Web-based learning interface
├── contracts/            # Data/API contracts
├── database/             # Database schema/import and supporting scripts
├── evaluation/           # Experimental results and test evidence
├── tests/                # Automated regression and functional tests
├── .env.example          # Configuration template (no real credentials)
├── Start_QuranBuddies.py  # Local application launcher
└── README.md
```

### Important AI Components

- `ai_engine/emotion_classifier.py` — rule-based English/Malay emotion identification and negation handling.
- `ai_engine/emotion_context.py` — contextual eligibility checks for emotion-related evidence.
- `ai_engine/chroma_knowledge_retriever.py` — semantic evidence retrieval and metadata restrictions.
- `ai_engine/production_rag.py` — evidence-grounded LLM response generation, validation and fallback.

## Dataset

The integrated MySQL snapshot contains:

| Data category | Recorded quantity |
| --- | ---: |
| Juz 30 surahs | 37 |
| Arabic Quranic verses | 564 |
| English and Malay translations (combined) | 1,128 |
| Selected Tajweed annotations | 40 |
| Quranic stories | 8 |
| Emotion mapping groups | 24 |

The group-curated emotion dataset contains 48 bilingual language records and 87 verse-evidence relationships. The stories and emotion mappings retain source references and are intended for educational research.

### Original Sources

- [Tanzil Project](https://tanzil.net/download/) — Arabic Quranic text.
- [QuranEnc](https://quranenc.com/en/home/api) — Quran translations.
- [Quran.ws Tajweed dataset](https://github.com/quran-ws/quran-tajweed) — Tajweed-related resources.
- QuranBuddies Group 5A — group-curated stories, emotion mappings and processing metadata.

**Group dataset on Kaggle:** Add the published or authorised shared dataset URL here: `<https://www.kaggle.com/datasets/apipo767/quranic-stories-and-emotion-mapping-dataset>`.

Source attribution, licensing restrictions and review metadata must be preserved. Third-party material should be obtained or redistributed only with the appropriate permission.

## Local Setup (Windows)

### Prerequisites

- Python 3.12 (the development environment used Python 3.12)
- MySQL Server and MySQL Workbench
- Git
- A DeepSeek API key for live LLM requests
- Authorised project dataset, MySQL dump and ChromaDB index (or project-specific index rebuilding procedure)

### 1. Clone the repository

```powershell
git clone https://github.com/WanApip/QuranBuddies.git
cd QuranBuddies
```

### 2. Create a local Python environment

```powershell
py -3.12 -m venv .venv_local
.\.venv_local\Scripts\python.exe -m pip install --upgrade pip
```

Install the applicable requirements files included in the release. To list them:

```powershell
Get-ChildItem -Recurse -File -Filter "requirements*.txt" | Select-Object FullName
```

For the integrated AI package, use its supplied compatible requirements lock file and LLM requirements. For example, if these files are present:

```powershell
.\.venv_local\Scripts\python.exe -m pip install -r ai_engine/requirements-lock.utf8.txt
.\.venv_local\Scripts\python.exe -m pip install -r ai_engine/requirements-llm.txt
```

Also follow any backend-specific dependency instructions included with the repository. Package installation and the required artifacts depend on which source files are included in the release.

### 3. Prepare the database

1. Start MySQL Server (development instances used port 3306).
2. Obtain the authorised `quranbuddies_dev.sql` database dump from the integrated project package.
3. Import it through MySQL Workbench (Server → Data Import or open and execute the SQL dump).
4. Ensure the `quranbuddies_dev` schema exists and create or configure a local application account with the required privileges.
5. Verify the connection and imported records.

```sql
USE quranbuddies_dev;
SHOW TABLES;
SELECT COUNT(*) FROM dataset_record_provenance;
```

The recorded development snapshot contained 2,029 provenance rows; this is not a distinct verse count.

### 4. Configure environment variables

Create a local `.env` file from the project's `.env.example` template:

```powershell
Copy-Item .env.example .env
```

Example configuration (replace placeholders with your own local values):

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=quranbuddies_app
DB_PASSWORD=YOUR_LOCAL_DATABASE_PASSWORD
DB_NAME=quranbuddies_dev
DEEPSEEK_API_KEY=YOUR_OWN_API_KEY
DEEPSEEK_BASE_URL=https://api.deepseek.com
QURANBUDDIES_LLM_MODEL=deepseek-flash
CHROMA_PERSIST_DIR=storage/chroma
```

Use the intended model configuration for the project's API account. Never commit your real `.env`, database passwords or API keys.

### 5. Prepare the vector index

Place the authorised ChromaDB snapshot at the configured `CHROMA_PERSIST_DIR`, or follow the supplied project documentation to build the index from the compatible dataset. A source-only repository does not automatically include the imported database, large protected dataset archives or generated vector index.

Development-staging content must remain separate from production-authorised evidence. Do not modify review or approval flags merely to make a query return an answer.

### 6. Start the chatbot

Run from the project root:

```powershell
.\.venv_local\Scripts\python.exe Start_QuranBuddies.py
```

Keep the terminal open and visit:

**http://127.0.0.1:5000/app/**

This is the local Flask development server, not a production deployment. The original integrated system was run locally with MySQL, the compatible Chroma index and configured LLM access. A fresh clone requires those external dependencies and artifacts before the chatbot is fully functional.

## Evaluation and Results

The project compares incremental retrieval configurations using the same development knowledge base and embedding model.

| Configuration | Approach |
| --- | --- |
| B0 | Semantic retrieval baseline |
| B1 | Semantic retrieval + emotion metadata filtering |
| B2 | B1 + contextual eligibility filtering (proposed approach) |

### Comparative Retrieval

| Metric | B0 | B1 | B2 |
| --- | ---: | ---: | ---: |
| Rank-one emotion alignment (8 cases) | 50% | 100% | 100% |
| Rank-one contextual alignment (8 cases) | 25% | 37.5% | 100% |
| Overall retrieval coverage (12 cases) | 100% | 100% | 100% |
| Mean retrieval duration | 25.59 ms | 22.06 ms | 23.16 ms |

B2 reduced the emotion candidate pool from 48 to 22 records, a **54.17% reduction**, while improving alignment with the project-defined contextual policy. Its observed average retrieval time was approximately 1.10 ms higher than B1.

### Live LLM Integration and Functional Testing

| Evaluation | Recorded result |
| --- | --- |
| Local direct/routing integration checks | 9/9 passed |
| Original live LLM integration tests | 13/14 passed (92.86%) |
| Targeted retest after invalid-reference correction | 20/20 checks passed |
| Full development AI regression suite | 1,160 automated checks passed |

These are archived development results. Expected emotion labels were supplied during the controlled retrieval comparison; alignment is not independent emotion-classification accuracy or overall chatbot accuracy. The targeted retest is not a rerun of the complete original live suite.

Evidence is available in the integrated project's `evaluation/integration/` directory, including:

- `emotion_comparison_B0_B1_B2.json`
- `D12_10F_Development_AI_Summary.json`
- `D12_10F_Live_DeepSeek_20261217_000905.json`
- `D12_10F_L14_Retest_20261217_001822.json`

## Limitations and Future Work

- The application covers Juz 30 and selected annotations, stories and emotion mappings.
- The controlled retrieval and live integration test sets are small.
- Generic follow-up questions or unsupported requests can receive a controlled fallback.
- Independent religious expert review, larger unseen test sets, user testing and broader comparative evaluation remain priorities.
- The prototype is an educational research tool, not an authoritative Tafsir, religious ruling service, clinical assessment or production-ready application.

## Project Credits

Developed by QuranBuddies Group 5A (Payis Studio) for CSC649, Universiti Teknologi MARA (UiTM), 2026.

Retain attribution for third-party datasets and technologies. The repository's source-code licence should be selected with the agreement of all project contributors; it does not override the original content providers' terms.

## Selected Research References

- Lewis, P., et al. (2020). [Retrieval-augmented generation for knowledge-intensive NLP tasks](https://arxiv.org/abs/2005.11401).
- Wang, L., et al. (2024). [Multilingual E5 text embeddings: A technical report](https://arxiv.org/abs/2402.05672).
- Malhas, R., Mansour, W., & Elsayed, T. (2023). [Qur’an QA 2023 shared task: Overview of passage retrieval and reading comprehension tasks over the Holy Qur’an](https://doi.org/10.18653/v1/2023.arabicnlp-1.76).
- Ji, Z., et al. (2023). [Survey of hallucination in natural language generation](https://doi.org/10.1145/3571730).
