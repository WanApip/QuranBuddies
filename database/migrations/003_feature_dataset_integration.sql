-- QuranBuddies migration 003
-- Additive schema support for Danish Phase 3, 4 and 5.
-- No content approval or dataset import is performed.

ALTER TABLE stories
    ADD COLUMN lesson_ms TEXT NULL AFTER content_en,
    ADD COLUMN lesson_en TEXT NULL AFTER lesson_ms;

CREATE TABLE IF NOT EXISTS emotion_mapping_groups (
    mapping_id VARCHAR(100) NOT NULL,
    emotion_id VARCHAR(100) NOT NULL,
    title_ms VARCHAR(255) NOT NULL,
    title_en VARCHAR(255) NOT NULL,
    explanation_ms TEXT NOT NULL,
    explanation_en TEXT NOT NULL,
    reference_range VARCHAR(100) NOT NULL,
    source_id VARCHAR(100) NOT NULL,
    content_review_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    verified TINYINT(1) NOT NULL DEFAULT 0,
    PRIMARY KEY (mapping_id),
    CONSTRAINT fk_emg_emotion
        FOREIGN KEY (emotion_id)
        REFERENCES emotion_labels(emotion_id),
    CONSTRAINT fk_emg_source
        FOREIGN KEY (source_id)
        REFERENCES sources(source_id),
    CONSTRAINT chk_emg_review_status
        CHECK (
            content_review_status IN (
                'pending',
                'in_review',
                'approved',
                'rejected'
            )
        )
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS emotion_mapping_group_verses (
    mapping_id VARCHAR(100) NOT NULL,
    verse_id VARCHAR(10) NOT NULL,
    PRIMARY KEY (mapping_id, verse_id),
    CONSTRAINT fk_emgv_mapping
        FOREIGN KEY (mapping_id)
        REFERENCES emotion_mapping_groups(mapping_id),
    CONSTRAINT fk_emgv_verse
        FOREIGN KEY (verse_id)
        REFERENCES verses(verse_id)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dataset_record_provenance (
    entity_type VARCHAR(60) NOT NULL,
    entity_id VARCHAR(100) NOT NULL,
    dataset_phase VARCHAR(32) NOT NULL,
    dataset_version VARCHAR(40) NOT NULL,
    package_name VARCHAR(255) NOT NULL,
    package_sha256 CHAR(64) NOT NULL,
    source_file VARCHAR(512) NOT NULL,
    original_record_json JSON NOT NULL,
    original_review_status VARCHAR(64) NULL,
    reviewer VARCHAR(150) NULL,
    review_date DATE NULL,
    approved_for_rag TINYINT(1) NOT NULL DEFAULT 0,
    approved_for_public_display TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (
        entity_type,
        entity_id,
        dataset_phase,
        dataset_version
    )
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;
