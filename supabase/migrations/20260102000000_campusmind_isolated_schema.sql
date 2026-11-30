-- =============================================================================
-- CampusMind AI — Isolated Schema Migration
-- Designed for complete multi-tenant / shared Supabase project isolation.
-- All CampusMind tables and functions live in `campusmind.*`
-- Existing `public` schema and tables (e.g. TripPilot AI) are 100% untouched.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;

CREATE SCHEMA IF NOT EXISTS campusmind;

GRANT USAGE ON SCHEMA campusmind TO postgres, anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA campusmind GRANT ALL ON TABLES TO postgres, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA campusmind GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA campusmind GRANT SELECT ON TABLES TO anon;

-- 1. Academic & Administrative Departments
CREATE TABLE IF NOT EXISTS campusmind.departments (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. User Profiles and RBAC Roles
CREATE TABLE IF NOT EXISTS campusmind.profiles (
    id UUID PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'faculty', 'department_admin', 'super_admin')),
    department_id UUID REFERENCES campusmind.departments(id) ON DELETE SET NULL,
    avatar_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Institutional Documents
CREATE TABLE IF NOT EXISTS campusmind.documents (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    title VARCHAR(500) NOT NULL,
    filename VARCHAR(500) NOT NULL,
    file_type VARCHAR(50) NOT NULL,
    storage_path TEXT NOT NULL,
    department_id UUID REFERENCES campusmind.departments(id) ON DELETE SET NULL,
    uploaded_by UUID REFERENCES campusmind.profiles(id) ON DELETE SET NULL,
    document_category VARCHAR(100) NOT NULL DEFAULT 'general',
    academic_year VARCHAR(50) NOT NULL DEFAULT '2025-2026',
    version VARCHAR(50) DEFAULT '1.0',
    effective_date DATE,
    status VARCHAR(50) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded', 'draft', 'archived')),
    processing_status VARCHAR(50) NOT NULL DEFAULT 'uploaded' CHECK (processing_status IN ('uploaded', 'processing', 'indexed', 'failed')),
    checksum VARCHAR(128) NOT NULL,
    file_size_bytes BIGINT DEFAULT 0,
    chunk_count INT DEFAULT 0,
    page_count INT DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Document Chunks (Vector Embeddings + Full-Text Search TSV)
CREATE TABLE IF NOT EXISTS campusmind.document_chunks (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES campusmind.documents(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    chunk_index INT NOT NULL,
    page_number INT NOT NULL DEFAULT 1,
    section_title TEXT,
    token_count INT DEFAULT 0,
    metadata JSONB DEFAULT '{}'::jsonb,
    tsv TSVECTOR,
    embedding extensions.vector(768),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Full-Text Search Trigger for Chunks
CREATE OR REPLACE FUNCTION campusmind.document_chunks_tsv_trigger() RETURNS trigger AS $$
BEGIN
  NEW.tsv :=
    setweight(to_tsvector('english', COALESCE(NEW.section_title, '')), 'A') ||
    setweight(to_tsvector('english', COALESCE(NEW.content, '')), 'B');
  RETURN NEW;
END
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS tsvectorupdate ON campusmind.document_chunks;
CREATE TRIGGER tsvectorupdate BEFORE INSERT OR UPDATE
ON campusmind.document_chunks FOR EACH ROW EXECUTE PROCEDURE campusmind.document_chunks_tsv_trigger();

-- Indexes for Document Chunks
CREATE INDEX IF NOT EXISTS idx_cm_chunks_document_id ON campusmind.document_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_cm_chunks_page ON campusmind.document_chunks(page_number);
CREATE INDEX IF NOT EXISTS idx_cm_chunks_tsv ON campusmind.document_chunks USING GIN(tsv);
CREATE INDEX IF NOT EXISTS idx_cm_chunks_embedding_hnsw 
ON campusmind.document_chunks USING hnsw (embedding extensions.vector_cosine_ops)
WITH (m = 16, ef_construction = 64);

-- 5. Chat Conversations
CREATE TABLE IF NOT EXISTS campusmind.conversations (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES campusmind.profiles(id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL DEFAULT 'New Conversation',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. Chat Messages
CREATE TABLE IF NOT EXISTS campusmind.messages (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    conversation_id UUID NOT NULL REFERENCES campusmind.conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    answer_status VARCHAR(50) DEFAULT 'grounded' CHECK (answer_status IN ('grounded', 'unsupported', 'conflicting', 'clarification')),
    reasoning_steps JSONB DEFAULT '[]'::jsonb,
    latency_ms INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 7. Answer Evidence (Grounding / Citations)
CREATE TABLE IF NOT EXISTS campusmind.answer_evidence (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    message_id UUID NOT NULL REFERENCES campusmind.messages(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES campusmind.documents(id) ON DELETE CASCADE,
    chunk_id UUID REFERENCES campusmind.document_chunks(id) ON DELETE SET NULL,
    page_number INT NOT NULL,
    relevance_score FLOAT DEFAULT 0.0,
    citation_metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 8. Policy Conflicts & Supersession Tracking
CREATE TABLE IF NOT EXISTS campusmind.policy_conflicts (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    document_id_a UUID NOT NULL REFERENCES campusmind.documents(id) ON DELETE CASCADE,
    document_id_b UUID NOT NULL REFERENCES campusmind.documents(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    conflict_type VARCHAR(100) DEFAULT 'policy_divergence',
    confidence FLOAT DEFAULT 0.0,
    review_status VARCHAR(50) DEFAULT 'pending' CHECK (review_status IN ('pending', 'confirmed_superseded', 'resolved', 'dismissed')),
    reviewed_by UUID REFERENCES campusmind.profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 9. User Feedback
CREATE TABLE IF NOT EXISTS campusmind.feedback (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    user_id UUID REFERENCES campusmind.profiles(id) ON DELETE SET NULL,
    message_id UUID NOT NULL REFERENCES campusmind.messages(id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating >= 1 AND rating <= 5),
    comment TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 10. Evaluation Datasets, Runs, and Results
CREATE TABLE IF NOT EXISTS campusmind.evaluation_runs (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    dataset_name VARCHAR(255) NOT NULL,
    pipeline_type VARCHAR(100) NOT NULL DEFAULT 'hybrid_agentic',
    total_questions INT NOT NULL,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS campusmind.evaluation_results (
    id UUID PRIMARY KEY DEFAULT extensions.uuid_generate_v4(),
    run_id UUID NOT NULL REFERENCES campusmind.evaluation_runs(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    expected_answer TEXT,
    actual_answer TEXT NOT NULL,
    is_correct BOOLEAN DEFAULT false,
    faithfulness_score FLOAT DEFAULT 0.0,
    citation_precision FLOAT DEFAULT 0.0,
    latency_ms INT DEFAULT 0,
    citations JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 11. Hybrid Search Function
CREATE OR REPLACE FUNCTION campusmind.hybrid_search_chunks(
    query_text TEXT,
    query_embedding extensions.vector(768),
    match_count INT DEFAULT 10,
    filter_dept UUID DEFAULT NULL,
    filter_category VARCHAR DEFAULT NULL
)
RETURNS TABLE (
    chunk_id UUID,
    document_id UUID,
    content TEXT,
    page_number INT,
    section_title TEXT,
    doc_title VARCHAR,
    doc_version VARCHAR,
    doc_category VARCHAR,
    academic_year VARCHAR,
    vector_rank BIGINT,
    keyword_rank BIGINT,
    combined_score FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    WITH vector_matches AS (
        SELECT 
            dc.id AS c_id,
            ROW_NUMBER() OVER (ORDER BY (dc.embedding <=> query_embedding) ASC) AS v_rank
        FROM campusmind.document_chunks dc
        JOIN campusmind.documents d ON d.id = dc.document_id
        WHERE d.processing_status = 'indexed'
          AND (filter_dept IS NULL OR d.department_id = filter_dept)
          AND (filter_category IS NULL OR d.document_category = filter_category)
        ORDER BY (dc.embedding <=> query_embedding) ASC
        LIMIT 50
    ),
    keyword_matches AS (
        SELECT 
            dc.id AS c_id,
            ROW_NUMBER() OVER (ORDER BY ts_rank_cd(dc.tsv, plainto_tsquery('english', query_text)) DESC) AS k_rank
        FROM campusmind.document_chunks dc
        JOIN campusmind.documents d ON d.id = dc.document_id
        WHERE d.processing_status = 'indexed'
          AND dc.tsv @@ plainto_tsquery('english', query_text)
          AND (filter_dept IS NULL OR d.department_id = filter_dept)
          AND (filter_category IS NULL OR d.document_category = filter_category)
        ORDER BY ts_rank_cd(dc.tsv, plainto_tsquery('english', query_text)) DESC
        LIMIT 50
    ),
    fused AS (
        SELECT
            COALESCE(v.c_id, k.c_id) AS c_id,
            v.v_rank,
            k.k_rank,
            (COALESCE(1.0 / (60.0 + v.v_rank), 0.0) + COALESCE(1.0 / (60.0 + k.k_rank), 0.0))::float8 AS score
        FROM vector_matches v
        FULL OUTER JOIN keyword_matches k ON v.c_id = k.c_id
    )
    SELECT
        c.id AS chunk_id,
        c.document_id,
        c.content,
        c.page_number,
        c.section_title,
        d.title AS doc_title,
        d.version AS doc_version,
        d.document_category AS doc_category,
        d.academic_year,
        f.v_rank AS vector_rank,
        f.k_rank AS keyword_rank,
        f.score AS combined_score
    FROM fused f
    JOIN campusmind.document_chunks c ON c.id = f.c_id
    JOIN campusmind.documents d ON d.id = c.document_id
    ORDER BY f.score DESC
    LIMIT match_count;
END;
$$;

-- Enable Row Level Security (RLS)
ALTER TABLE campusmind.departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.answer_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.policy_conflicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE campusmind.feedback ENABLE ROW LEVEL SECURITY;

-- Read policies
DROP POLICY IF EXISTS "Public read departments" ON campusmind.departments;
CREATE POLICY "Public read departments" ON campusmind.departments FOR SELECT USING (true);

DROP POLICY IF EXISTS "Read documents" ON campusmind.documents;
CREATE POLICY "Read documents" ON campusmind.documents FOR SELECT USING (true);

DROP POLICY IF EXISTS "Read document chunks" ON campusmind.document_chunks;
CREATE POLICY "Read document chunks" ON campusmind.document_chunks FOR SELECT USING (true);

DROP POLICY IF EXISTS "Read policy conflicts" ON campusmind.policy_conflicts;
CREATE POLICY "Read policy conflicts" ON campusmind.policy_conflicts FOR SELECT USING (true);

-- User-scoped policies
DROP POLICY IF EXISTS "Users access own profile" ON campusmind.profiles;
CREATE POLICY "Users access own profile" ON campusmind.profiles FOR ALL USING (auth.uid() = id);

DROP POLICY IF EXISTS "Users access own conversations" ON campusmind.conversations;
CREATE POLICY "Users access own conversations" ON campusmind.conversations FOR ALL USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users access own messages" ON campusmind.messages;
CREATE POLICY "Users access own messages" ON campusmind.messages FOR ALL USING (
    EXISTS (SELECT 1 FROM campusmind.conversations WHERE conversations.id = messages.conversation_id AND conversations.user_id = auth.uid())
);

DROP POLICY IF EXISTS "Users access own feedback" ON campusmind.feedback;
CREATE POLICY "Users access own feedback" ON campusmind.feedback FOR ALL USING (auth.uid() = user_id);

-- Storage bucket for college documents
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'college-documents',
    'college-documents',
    false,
    52428800,
    ARRAY['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'text/csv', 'text/plain']
) ON CONFLICT (id) DO UPDATE SET
    public = false,
    file_size_limit = 52428800;

-- Storage access policies
DROP POLICY IF EXISTS "Authenticated users can upload college documents" ON storage.objects;
CREATE POLICY "Authenticated users can upload college documents"
ON storage.objects FOR INSERT
TO authenticated
WITH CHECK (bucket_id = 'college-documents');

DROP POLICY IF EXISTS "Authenticated users can read college documents" ON storage.objects;
CREATE POLICY "Authenticated users can read college documents"
ON storage.objects FOR SELECT
TO authenticated
USING (bucket_id = 'college-documents');
