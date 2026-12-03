-- Allow 'retryable' in documents.processing_status CHECK constraint
ALTER TABLE documents
    DROP CONSTRAINT IF EXISTS documents_processing_status_check;

ALTER TABLE documents
    ADD CONSTRAINT documents_processing_status_check
    CHECK (processing_status IN ('uploaded', 'processing', 'retryable', 'indexed', 'failed'));
