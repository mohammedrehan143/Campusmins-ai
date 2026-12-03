-- Durable PostgreSQL-backed ingestion job queue for background OCR & indexing workers.
-- Run as the table owner in Supabase SQL Editor.
SET search_path TO campusmind, public;

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status VARCHAR(50) NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'processing', 'retryable', 'completed', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ NULL,
    completed_at TIMESTAMPTZ NULL,
    locked_at TIMESTAMPTZ NULL,
    locked_by VARCHAR(255) NULL,
    lease_expires_at TIMESTAMPTZ NULL,
    last_error TEXT NULL,
    next_retry_at TIMESTAMPTZ NULL
);

-- Prevent duplicate active jobs for the same document.
CREATE UNIQUE INDEX IF NOT EXISTS idx_ingestion_jobs_active_doc
    ON ingestion_jobs (document_id)
    WHERE status IN ('queued', 'processing', 'retryable');

-- Efficiently claim the next queued/retryable or lease-expired job.
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_claimable
    ON ingestion_jobs (status, next_retry_at, created_at);
