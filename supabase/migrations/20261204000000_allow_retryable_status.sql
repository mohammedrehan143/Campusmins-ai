-- Run this migration as the table owner in the Supabase SQL Editor.
-- Targets the campusmind schema (and falls back to public if used there).
SET search_path TO campusmind, public;

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS last_processed_page INTEGER DEFAULT 0,
    ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0;

ALTER TABLE documents
    DROP CONSTRAINT IF EXISTS documents_processing_status_check;

ALTER TABLE documents
    ADD CONSTRAINT documents_processing_status_check
    CHECK (processing_status IN ('uploaded', 'processing', 'retryable', 'indexed', 'failed'));
