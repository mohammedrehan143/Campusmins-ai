-- Add durable ingestion checkpointing columns to documents table
ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS last_processed_page INTEGER DEFAULT 0,
    ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0;
