-- =====================================================
-- QURANBUDDIES DATABASE SCHEMA
-- Version: 0.1 DRAFT
-- Database: quranbuddies_dev
-- MySQL: 8.0+
--
-- IMPORTANT:
-- Proposed schema only.
-- Await dataset and annotation approval before importing
-- production records or freezing the schema.
-- =====================================================

USE quranbuddies_dev;

-- 1. SOURCE REGISTER
CREATE TABLE IF NOT EXISTS sources (
    source_id VARCHAR(100) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    publisher VARCHAR(255),
    source_type VARCHAR(60),
    version VARCHAR(100),
    edition VARCHAR(150),
    publication_date DATE,
    license_info VARCHAR(255),
    license_url VARCHAR(2048),
    attribution TEXT,
    source_url TEXT,
    notes TEXT,
    manifest_json JSON,
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 2. SURAHS
CREATE TABLE IF NOT EXISTS surahs (
    surah_no SMALLINT UNSIGNED PRIMARY KEY,
    surah_name_ar VARCHAR(150),
    surah_name_en VARCHAR(150),
    surah_name_ms VARCHAR(150),
    ayah_count SMALLINT UNSIGNED
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 3. QURANIC VERSES
CREATE TABLE IF NOT EXISTS verses (
    verse_id VARCHAR(10) PRIMARY KEY,
    surah_no SMALLINT UNSIGNED NOT NULL,
    ayah_no SMALLINT UNSIGNED NOT NULL,
    arabic_text TEXT NOT NULL,
    arabic_source_id VARCHAR(100) NOT NULL,
    text_edition VARCHAR(100) NOT NULL,
    text_version VARCHAR(50),
    arabic_text_sha256 CHAR(64),
    scope VARCHAR(32) NOT NULL DEFAULT 'Juz 30',
    content_review_status VARCHAR(40) NOT NULL DEFAULT 'pending',
    verified BOOLEAN NOT NULL DEFAULT FALSE,

    UNIQUE KEY uq_surah_ayah (surah_no, ayah_no),

    CONSTRAINT fk_verse_surah
        FOREIGN KEY (surah_no)
        REFERENCES surahs(surah_no),

    CONSTRAINT fk_verse_source
        FOREIGN KEY (arabic_source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 4. TRANSLATIONS
CREATE TABLE IF NOT EXISTS translations (
    translation_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    verse_id VARCHAR(10) NOT NULL,
    language_code CHAR(2) NOT NULL,
    translation_text TEXT NOT NULL,
    footnotes TEXT NULL,
    translator VARCHAR(255),
    quranenc_record_id VARCHAR(64),
    content_review_status VARCHAR(40) NOT NULL DEFAULT 'pending',
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    source_id VARCHAR(100) NOT NULL,
    translation_version VARCHAR(100) NULL,

    UNIQUE KEY uq_translation_version (
        verse_id,
        language_code,
        source_id,
        translation_version
    ),

    CONSTRAINT fk_translation_verse
        FOREIGN KEY (verse_id)
        REFERENCES verses(verse_id),

    CONSTRAINT fk_translation_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 5. TAJWEED RULES
CREATE TABLE IF NOT EXISTS tajweed_rules (
    rule_id VARCHAR(100) PRIMARY KEY,
    rule_name_ar VARCHAR(255),
    rule_name_ms VARCHAR(255),
    rule_name_en VARCHAR(255),
    description_ms TEXT,
    description_en TEXT,
    source_id VARCHAR(100),
    verified BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT fk_rule_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 6. TAJWEED ANNOTATIONS
CREATE TABLE IF NOT EXISTS tajweed_annotations (
    annotation_id VARCHAR(100) PRIMARY KEY,
    verse_id VARCHAR(10) NOT NULL,
    rule_id VARCHAR(100) NOT NULL,
    start_offset INT UNSIGNED NOT NULL,
    end_offset INT UNSIGNED NOT NULL,
    offset_unit VARCHAR(40) NOT NULL,
    text_edition VARCHAR(100) NOT NULL,
    reviewed_phrase TEXT NULL,
    verse_text_sha256 CHAR(64) NULL,
    note_ms TEXT,
    note_en TEXT,
    source_id VARCHAR(100) NOT NULL,
    reviewed_by VARCHAR(150),
    content_review_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    verified BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT chk_annotation_span
        CHECK (end_offset > start_offset),

    CONSTRAINT fk_annotation_verse
        FOREIGN KEY (verse_id)
        REFERENCES verses(verse_id),

    CONSTRAINT fk_annotation_rule
        FOREIGN KEY (rule_id)
        REFERENCES tajweed_rules(rule_id),

    CONSTRAINT fk_annotation_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



CREATE TABLE IF NOT EXISTS stories (
    story_id VARCHAR(100) PRIMARY KEY,
    title_ms VARCHAR(255),
    title_en VARCHAR(255),
    content_ms TEXT,
    content_en TEXT,
    lesson_ms TEXT NULL,
    lesson_en TEXT NULL,
    source_id VARCHAR(100) NOT NULL,
    content_review_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    verified BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT fk_story_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 8. STORY-VERSE RELATIONSHIPS
CREATE TABLE IF NOT EXISTS story_verse_refs (
    story_id VARCHAR(100) NOT NULL,
    verse_id VARCHAR(10) NOT NULL,

    PRIMARY KEY (story_id, verse_id),

    FOREIGN KEY (story_id)
        REFERENCES stories(story_id),

    FOREIGN KEY (verse_id)
        REFERENCES verses(verse_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 9. EMOTION LABELS
CREATE TABLE IF NOT EXISTS emotion_labels (
    emotion_id VARCHAR(100) PRIMARY KEY,
    label_ms VARCHAR(150) NOT NULL,
    label_en VARCHAR(150) NOT NULL,
    description_ms TEXT,
    description_en TEXT,
    source_id VARCHAR(100) NOT NULL,
    verified BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT fk_emotion_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 10. EMOTION-VERSE MAPPINGS
CREATE TABLE IF NOT EXISTS emotion_verse_mappings (
    mapping_id VARCHAR(100) PRIMARY KEY,
    emotion_id VARCHAR(100) NOT NULL,
    verse_id VARCHAR(10) NOT NULL,
    rationale_ms TEXT,
    rationale_en TEXT,
    source_id VARCHAR(100) NOT NULL,
    verified BOOLEAN NOT NULL DEFAULT FALSE,

    FOREIGN KEY (emotion_id)
        REFERENCES emotion_labels(emotion_id),

    FOREIGN KEY (verse_id)
        REFERENCES verses(verse_id),

    FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



CREATE TABLE IF NOT EXISTS knowledge_records (
    record_id VARCHAR(100) PRIMARY KEY,
    category VARCHAR(60) NOT NULL,
    snippet TEXT NOT NULL,
    language_code CHAR(2) NOT NULL,
    source_id VARCHAR(100) NOT NULL,
    content_review_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_knowledge_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



-- 12. KNOWLEDGE RECORD TO VERSE RELATIONSHIPS
CREATE TABLE IF NOT EXISTS knowledge_record_verses (
    record_id VARCHAR(100) NOT NULL,
    verse_id VARCHAR(10) NOT NULL,

    PRIMARY KEY (record_id, verse_id),

    FOREIGN KEY (record_id)
        REFERENCES knowledge_records(record_id),

    FOREIGN KEY (verse_id)
        REFERENCES verses(verse_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- =====================================================
-- END OF QURANBUDDIES SCHEMA DRAFT
-- =====================================================
