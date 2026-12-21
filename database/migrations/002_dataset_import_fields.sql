-- QuranBuddies migration 002 – compatibility with Danish Phase 2 v3
-- Based on Daniel's live SHOW COLUMNS output after migration 001.
-- The sources, surahs, verses and translations tables already contain the
-- other fields required by the importer. Only verses.scope is missing.

ALTER TABLE verses
    ADD COLUMN scope VARCHAR(32) NOT NULL DEFAULT 'Juz 30' AFTER arabic_text_sha256;
