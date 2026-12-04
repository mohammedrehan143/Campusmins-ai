-- =============================================================================
-- CampusMind AI — Extend Knowledge Gap Queue Schema
-- Target schema: campusmind
-- Safe & idempotent: creates table if missing and adds new queue columns.
-- =============================================================================

SET search_path TO campusmind, public, extensions;

CREATE TABLE IF NOT EXISTS campusmind.knowledge_gaps (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    query TEXT NOT NULL,
    normalized_query VARCHAR(500) NOT NULL,
    missing_detail TEXT NULL,
    user_id UUID NULL REFERENCES campusmind.profiles(id) ON DELETE SET NULL,
    conversation_id UUID NULL REFERENCES campusmind.conversations(id) ON DELETE SET NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    admin_notified BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE campusmind.knowledge_gaps
    ADD COLUMN IF NOT EXISTS detected_topic VARCHAR(120) DEFAULT 'General',
    ADD COLUMN IF NOT EXISTS department_id UUID NULL REFERENCES campusmind.departments(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS question_variations JSONB DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS admin_notes JSONB DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS document_id UUID NULL REFERENCES campusmind.documents(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS verification_result JSONB NULL,
    ADD COLUMN IF NOT EXISTS resolution_notes TEXT NULL,
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT NULL,
    ADD COLUMN IF NOT EXISTS resolved_by UUID NULL REFERENCES campusmind.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS activity_history JSONB DEFAULT '[]'::jsonb;

-- Normalize any legacy 'open' rows to 'pending' and 'dismissed' to 'rejected'
UPDATE campusmind.knowledge_gaps SET status = 'pending' WHERE status = 'open';
UPDATE campusmind.knowledge_gaps SET status = 'rejected' WHERE status = 'dismissed';

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON c.conrelid = t.oid
        JOIN pg_namespace n ON t.relnamespace = n.oid
        WHERE n.nspname = 'campusmind'
          AND t.relname = 'knowledge_gaps'
          AND c.conname = 'knowledge_gaps_status_check'
    ) THEN
        ALTER TABLE campusmind.knowledge_gaps DROP CONSTRAINT knowledge_gaps_status_check;
    END IF;
    ALTER TABLE campusmind.knowledge_gaps
        ADD CONSTRAINT knowledge_gaps_status_check
        CHECK (status IN ('pending', 'under_review', 'document_uploaded', 'resolved', 'rejected', 'open', 'dismissed'));
END $$;

CREATE INDEX IF NOT EXISTS idx_cm_knowledge_gaps_norm_status
    ON campusmind.knowledge_gaps (normalized_query, status);

CREATE INDEX IF NOT EXISTS idx_cm_knowledge_gaps_topic_status
    ON campusmind.knowledge_gaps (detected_topic, status);

CREATE INDEX IF NOT EXISTS idx_cm_knowledge_gaps_status_occ
    ON campusmind.knowledge_gaps (status, occurrence_count DESC, updated_at DESC);

GRANT ALL ON TABLE campusmind.knowledge_gaps TO postgres, service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE campusmind.knowledge_gaps TO authenticated;
GRANT SELECT ON TABLE campusmind.knowledge_gaps TO anon;
