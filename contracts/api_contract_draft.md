# QURANBUDDIES
## Shared API & Database Contract

**Project:** CSC649 – Special Topics in Computer Science, Group 5A  
**Prepared for:** Daniel, Afif, Danish and Kimi  
**Date:** 14 December 2026  
**Status:** PROVISIONAL – Pending team review and approval.

---

## 1. Purpose

This document establishes a shared technical agreement between all four QuranBuddies developers.

Its purpose is to ensure that the backend, database, AI engine, verified dataset and frontend use compatible data structures and communication interfaces.

All members must review the sections relevant to their responsibilities before the contract is finalised.

## 2. Project Scope

QuranBuddies covers Juz 30 (Juz Amma) and supports three main features:

1. General and verse-specific Tajweed assistance.
2. Quranic stories and lessons.
3. Emotion-aware Quranic verse recommendations.

The system uses:
- One pretrained Large Language Model (LLM).
- Retrieval-Augmented Generation (RAG).
- MySQL for structured data.
- ChromaDB for semantic retrieval.
- Python Flask for backend APIs.
- HTML, CSS and JavaScript for the frontend.

Supported languages:
- Bahasa Melayu (ms).
- English (en).

Approved Quranic Arabic text and translations must not be modified or invented by the LLM.

## 3. Team Responsibilities

| Member | Main responsibility |
|---|---|
| Daniel | Backend, MySQL, Flask APIs, ChromaDB integration and system integration |
| Afif | AI engine, embeddings, retrieval, LLM and RAG |
| Danish | Verified Quranic dataset, Tajweed annotations, stories, emotion mappings and QA |
| Kimi | Frontend, chatbot interface, bilingual display and Tajweed highlighting |

### Integration boundaries

- Daniel manages database structures and backend communication.
- Afif manages retrieval algorithms and AI generation.
- Danish manages religious content verification and dataset quality.
- Kimi manages frontend rendering and user experience.

No member should independently change shared API structures without informing the other members.

---

## 4. API Specification

**Proposed local base URL:**

`http://127.0.0.1:5000`

**Data format:** JSON

### 4.1 Health API

Method: GET

Endpoint: `/api/health`

Purpose:
- Check whether the Flask backend is running.
- Allow frontend and integration testing to verify service availability.

The exact response structure is pending agreement.

### 4.2 Chat API

Method: POST

Endpoint: `/api/chat`

Purpose:
- Receive user questions.
- Process Malay and English messages.
- Connect the AI/RAG workflow.
- Return answers with citations and relevant Quranic references.

**Proposed request:**

```json
{
  "message": "Apa itu Ikhfa?",
  "conversation_id": "demo-001"
}
```

Required response fields:

| Field | Description |
|---|---|
| detected_language | Detected language (ms/en) |
| intent | Detected question intent |
| answer | Generated answer |
| citations | Supporting source citations |
| verses | Related Quranic verses |
| tajweed_annotations | Reviewed Tajweed annotations |
| confidence_status | Evidence/support status |
| processing_ms | Processing duration |

**Proposed response example:**

```json
{
  "detected_language": "ms",
  "intent": null,
  "answer": "Contoh jawapan dalam Bahasa Melayu.",
  "citations": [],
  "verses": [],
  "tajweed_annotations": [],
  "confidence_status": null,
  "processing_ms": 0
}
```

Note: Exact intent values, confidence statuses and nested JSON structures require Afif and Kimi's approval.

### 4.3 Exact Verse API

Method: POST

Endpoint: `/api/verse`

Purpose:
- Retrieve a specific Quranic verse.
- Retrieve its approved translations.
- Retrieve reviewed Tajweed annotations.

**Proposed request:**

```json
{
  "surah_no": 113,
  "ayah_no": 2
}
```

Required verse fields:

- verse_id
- surah_no
- ayah_no
- arabic_text
- translation_ms
- translation_en
- Source/version/licence provenance

Required Tajweed annotation fields:

- annotation_id
- verse_id
- rule_id
- Reviewed phrase/span offsets
- note_ms
- note_en
- source_id
- verified

**Proposed response:**

```json
{
  "verse": {
    "verse_id": "113:2",
    "surah_no": 113,
    "ayah_no": 2,
    "arabic_text": "<approved Arabic text>",
    "translation_ms": "<approved Malay translation>",
    "translation_en": "<approved English translation>"
  },
  "tajweed_annotations": []
}
```

The exact response wrapper is provisional.

**Important rules:**
- Exact verse lookup must use MySQL.
- Do not use semantic similarity search for exact verse retrieval.
- Return only reviewed annotations.
- Do not generate or invent Quranic text.
- If no reviewed annotation exists, indicate its unavailability.

---

## 5. AI Retrieval Result Contract

Afif's existing retrieval handoff specifies these fields:

| Field | Description |
|---|---|
| record_id | Unique knowledge record identifier |
| category | Knowledge category |
| verse_ids | Related Quranic verse IDs |
| snippet | Retrieved text |
| language | en or ms |
| score | Retrieval score |
| source_id | Source identifier |
| verified | Verification status |

Example:

```json
{
  "record_id": "MOCK-TJ-001-EN",
  "category": "tajweed",
  "verse_ids": [],
  "snippet": "Mock test record.",
  "language": "en",
  "score": 0.0,
  "source_id": "MOCK-SOURCE-001",
  "verified": false
}
```

Rules:
- Preserve the original record and source IDs.
- ChromaDB IDs must map consistently to original records.
- Retrieval scores are calculated during retrieval.
- Mock records must not be treated as verified production content.
- Production ingestion must use Danish's reviewed dataset.

### 5.1 Provisional Embedding Configuration

Based on Afif's handoff:

| Setting | Proposed configuration |
|---|---|
| Model | intfloat/multilingual-e5-small |
| Dimensions | 384 |
| Maximum length | 512 tokens |
| Document prefix | passage: |
| Query prefix | query: |
| Normalisation | L2 |
| Metric | Cosine |
| Initial retrieval depth | Top 3 |

The exact model revision and score interpretation must be confirmed with Afif.

---

## 6. MySQL Database Requirements

Daniel is responsible for designing and implementing the MySQL database.

The database must support these data categories:

| Data category | Required information |
|---|---|
| Surahs and verses | Surah number, ayah number, Arabic text, verse ID |
| Translations | Approved Malay and English translations |
| Tajweed rules | Rule identifiers and explanations |
| Tajweed annotations | Annotation ID, verse ID, rule ID, offsets, bilingual notes and verification status |
| Stories and lessons | Reviewed story content and Quranic references |
| Emotion mappings | Reviewed emotion labels and related verse mappings |
| Sources | Source IDs, versions, dates, licences and attribution |

The final SQL table structures and column definitions are still subject to approval.

### Database integrity rules

1. Use stable verse identifiers such as `113:2`.
2. Preserve original source identifiers.
3. Maintain source provenance.
4. Store verification status.
5. Do not overwrite approved Quranic text.
6. Use consistent Arabic text for annotation offsets.
7. Ensure database records match the frontend's highlighting requirements.

---

## 7. Danish – Dataset and QA Requirements

Danish is responsible for:

1. Source register and provenance.
2. Juz 30 Arabic Quranic text.
3. Approved Malay and English translations.
4. Selected Tajweed rules and 30–50 reviewed annotations.
5. 5–8 Quranic stories and lessons.
6. 4–6 emotion labels.
7. 20–30 reviewed emotion-to-verse mappings.
8. Bilingual benchmark questions and paraphrases.
9. Independent evaluation questions.
10. Reviewer rubric and annotation/change history.

### What Danish needs from Daniel

- Final proposed MySQL table structure.
- Database field definitions.
- Annotation offset convention.

### What Danish needs from Afif

- Gold-question JSON structure.
- Evaluation query requirements.

### What Danish needs from Kimi

- Tajweed highlighting requirements.
- Frontend annotation display requirements.

---

## 8. Kimi – Frontend Integration Requirements

Kimi's frontend must consume the agreed `/api/chat` and `/api/verse` responses.

The frontend must support:

- English and Malay answers.
- Arabic Quranic text.
- Approved translations.
- Surah and ayah references.
- Verified Tajweed highlighting.
- Quranic stories and lessons.
- Emotion-aware verse recommendations.
- Citation display.
- Loading indicators.
- Error handling.
- Unsupported-question responses.
- Responsive and accessible design.

### What Kimi needs from Daniel

1. Sample `/api/chat` response.
2. Sample `/api/verse` response.
3. API endpoint documentation.
4. Tajweed annotation offset conventions.

### What Kimi needs from Afif

- Language detection behaviour.
- Intent labels.
- Answer structure.
- Citation structure.

### What Kimi needs from Danish

- Approved Arabic samples.
- Reviewed Tajweed annotations.
- Annotation offsets.
- UX labels and content requirements.

---

## 9. Error Handling and Unsupported Questions

The team must agree on:

- Invalid request responses.
- Missing verse responses.
- Unsupported question responses.
- Internal server error responses.
- Confidence status values.
- Error JSON structure.
- Malay and English fallback messages.

If the system cannot verify an answer using available Juz 30 sources, it must communicate that limitation instead of inventing religious information.

The final error codes and response structures remain pending approval.

---

## 10. Logging and Security

Daniel is responsible for backend logging.

The project should record:

- Detected language.
- Intent.
- Retrieval record IDs.
- Processing latency.
- Response status.
- API token usage.

Security requirements:

1. Keep credentials in `.env`.
2. Never commit `.env` to GitHub.
3. Use `.env.example` for configuration templates.
4. Exclude virtual environments from Git.
5. Avoid storing unnecessary sensitive user messages.
6. Protect emotion-related user information.
7. Document dependencies and setup instructions.

---

## 11. Integration and Testing Plan

### Milestone 1 – Contract Agreement

All four members review and approve the shared data structures.

### Milestone 2 – Database Integration

- Danish provides sample verified records.
- Daniel imports the records into MySQL.
- Test exact verse retrieval, including `113:2`.
- Verify reviewed Tajweed annotations.

### Milestone 3 – AI Integration

- Afif provides the working retrieval interface.
- Daniel connects ChromaDB and backend services.
- Test Malay and English Tajweed questions.

### Milestone 4 – Frontend Integration

- Daniel provides working API responses.
- Kimi connects the frontend.
- Test chatbot answers, citations and Tajweed highlighting.

### Milestone 5 – Complete System Testing

Test all three project features:

1. Tajweed assistance.
2. Quranic stories and lessons.
3. Emotion-aware verse recommendations.

### Daniel's backend completion criteria

- MySQL schema and migrations implemented.
- Dataset importer working.
- Exact verse retrieval working.
- Flask API endpoints working.
- ChromaDB integration working.
- Stable retrieval/source identifiers.
- Integration tests completed.
- API documentation provided.
- Frontend and AI engine successfully connected.

---

## 12. Outstanding Decisions and Team Approval

The following decisions must be confirmed before the contract is frozen.

| Decision | Responsible members | Status |
|---|---|---|
| Final chat response structure | Daniel, Afif, Kimi | Pending |
| Intent labels | Afif, Daniel, Kimi | Pending |
| Confidence status values | Afif, Daniel, Kimi | Pending |
| Citation structure | Afif, Kimi, Daniel | Pending |
| Verse response structure | Daniel, Danish, Kimi | Pending |
| Tajweed offset convention | Daniel, Danish, Kimi | Pending |
| Fixed Arabic text edition | Danish, Daniel, Kimi | Pending |
| Story and emotion data structure | Danish, Daniel, Afif, Kimi | Pending |
| Error response structure | Daniel, Afif, Kimi | Pending |
| Embedding model revision | Afif, Daniel | Pending |
| Final LLM model/provider | Afif, Group | Pending |
| Source and licence policy | Danish, Group | Pending |

### Approval Record

| Member | Approval | Notes |
|---|---|---|
| Daniel | Pending | Backend and database |
| Afif | Pending | AI and RAG |
| Danish | Pending | Dataset and QA |
| Kimi | Pending | Frontend and UX |

**Finalisation rule:** This document remains a draft until the relevant members approve the specifications affecting their components.

All approved changes must be shared with the other members.

---

## 13. Final Objective

The objective of this contract is to ensure that all four developers can independently develop their assigned components and integrate them into one working QuranBuddies system.

**Danish provides verified information.**

**Afif provides AI and RAG capabilities.**

**Daniel provides backend and database integration.**

**Kimi provides the user interface.**

Together, these components form the complete QuranBuddies application.