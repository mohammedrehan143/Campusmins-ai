-- =============================================================================
-- CampusMind AI — Knowledge Gaps Table Migration
-- Target schema: campusmind (isolated schema matching session search_path)
-- Safe & idempotent: never drops or truncates existing tables or data.
-- =============================================================================

SET search_path TO campusmind, public, extensions;

CREATE TABLE IF NOT EXISTS campusmind.knowledge_gaps (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    query TEXT NOT NULL,
    normalized_query VARCHAR(500) NOT NULL,
    missing_detail TEXT NULL,
    user_id UUID NULL REFERENCES campusmind.profiles(id) ON DELETE SET NULL,
    conversation_id UUID NULL REFERENCES campusmind.conversations(id) ON DELETE SET NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'resolved', 'dismissed')),
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    admin_notified BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cm_knowledge_gaps_norm_status
    ON campusmind.knowledge_gaps (normalized_query, status);

CREATE INDEX IF NOT EXISTS idx_cm_knowledge_gaps_status_occ
    ON campusmind.knowledge_gaps (status, occurrence_count DESC, updated_at DESC);

GRANT ALL ON TABLE campusmind.knowledge_gaps TO postgres, service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE campusmind.knowledge_gaps TO authenticated;
GRANT SELECT ON TABLE campusmind.knowledge_gaps TO anon;

-- Ensure campusmind.messages.answer_status allows 'retrieval_error' safely
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON c.conrelid = t.oid
        JOIN pg_namespace n ON t.relnamespace = n.oid
        WHERE n.nspname = 'campusmind'
          AND t.relname = 'messages'
          AND c.conname = 'messages_answer_status_check'
    ) THEN
        ALTER TABLE campusmind.messages DROP CONSTRAINT messages_answer_status_check;
    END IF;
    ALTER TABLE campusmind.messages
        ADD CONSTRAINT messages_answer_status_check
        CHECK (answer_status IN ('grounded', 'unsupported', 'conflicting', 'clarification', 'retrieval_error'));
EXCEPTION
    WHEN undefined_table THEN
        NULL;
END $$;
