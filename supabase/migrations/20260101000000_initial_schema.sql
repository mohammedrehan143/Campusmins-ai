-- =============================================================================
-- CampusMind AI — Supabase Initial Schema & Vector Engine
-- =============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Academic & Administrative Departments
CREATE TABLE IF NOT EXISTS public.departments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. User Profiles and RBAC Roles
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'faculty', 'department_admin', 'super_admin')),
    department_id UUID REFERENCES public.departments(id) ON DELETE SET NULL,
    avatar_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Institutional Documents
CREATE TABLE IF NOT EXISTS public.documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(500) NOT NULL,
    filename VARCHAR(500) NOT NULL,
    file_type VARCHAR(50) NOT NULL,
    storage_path TEXT NOT NULL,
    department_id UUID REFERENCES public.departments(id) ON DELETE SET NULL,
    uploaded_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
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
CREATE TABLE IF NOT EXISTS public.document_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    chunk_index INT NOT NULL,
    page_number INT NOT NULL DEFAULT 1,
    section_title TEXT,
    token_count INT DEFAULT 0,
    metadata JSONB DEFAULT '{}'::jsonb,
    tsv TSVECTOR,
    embedding vector(768),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Full-Text Search Trigger for Chunks
CREATE OR REPLACE FUNCTION document_chunks_tsv_trigger() RETURNS trigger AS $$
BEGIN
  NEW.tsv :=
    setweight(to_tsvector('english', COALESCE(NEW.section_title, '')), 'A') ||
    setweight(to_tsvector('english', COALESCE(NEW.content, '')), 'B');
  RETURN NEW;
END
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS tsvectorupdate ON public.document_chunks;
CREATE TRIGGER tsvectorupdate BEFORE INSERT OR UPDATE
ON public.document_chunks FOR EACH ROW EXECUTE PROCEDURE document_chunks_tsv_trigger();

-- Indexes for Document Chunks
CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON public.document_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_page ON public.document_chunks(page_number);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv ON public.document_chunks USING GIN(tsv);
-- HNSW Vector index for fast cosine similarity search
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw 
ON public.document_chunks USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);

-- 5. Chat Conversations
CREATE TABLE IF NOT EXISTS public.conversations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL DEFAULT 'New Conversation',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. Chat Messages
CREATE TABLE IF NOT EXISTS public.messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    conversation_id UUID NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    answer_status VARCHAR(50) DEFAULT 'grounded' CHECK (answer_status IN ('grounded', 'unsupported', 'conflicting', 'clarification')),
    reasoning_steps JSONB DEFAULT '[]'::jsonb,
    latency_ms INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 7. Answer Evidence (Grounding / Citations)
CREATE TABLE IF NOT EXISTS public.answer_evidence (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    message_id UUID NOT NULL REFERENCES public.messages(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    chunk_id UUID REFERENCES public.document_chunks(id) ON DELETE SET NULL,
    page_number INT NOT NULL,
    relevance_score FLOAT DEFAULT 0.0,
    citation_metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 8. Policy Conflicts & Supersession Tracking
CREATE TABLE IF NOT EXISTS public.policy_conflicts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id_a UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    document_id_b UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    conflict_type VARCHAR(100) DEFAULT 'policy_divergence',
    confidence FLOAT DEFAULT 0.0,
    review_status VARCHAR(50) DEFAULT 'pending' CHECK (review_status IN ('pending', 'confirmed_superseded', 'resolved', 'dismissed')),
    reviewed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 9. User Feedback
CREATE TABLE IF NOT EXISTS public.feedback (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    message_id UUID NOT NULL REFERENCES public.messages(id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating >= 1 AND rating <= 5),
    comment TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 10. Evaluation Datasets, Runs, and Results
CREATE TABLE IF NOT EXISTS public.evaluation_runs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    dataset_name VARCHAR(255) NOT NULL,
    pipeline_type VARCHAR(100) NOT NULL DEFAULT 'hybrid_agentic',
    total_questions INT NOT NULL,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.evaluation_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    run_id UUID NOT NULL REFERENCES public.evaluation_runs(id) ON DELETE CASCADE,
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

-- =============================================================================
-- Hybrid Search Function (Vector Cosine + Full-Text Search with RRF)
-- =============================================================================
CREATE OR REPLACE FUNCTION hybrid_search_chunks(
    query_text TEXT,
    query_embedding vector(768),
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
        FROM public.document_chunks dc
        JOIN public.documents d ON d.id = dc.document_id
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
        FROM public.document_chunks dc
        JOIN public.documents d ON d.id = dc.document_id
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
            (COALESCE(1.0 / (60.0 + v.v_rank), 0.0) + COALESCE(1.0 / (60.0 + k.k_rank), 0.0)) AS score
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
    JOIN public.document_chunks c ON c.id = f.c_id
    JOIN public.documents d ON d.id = c.document_id
    ORDER BY f.score DESC
    LIMIT match_count;
END;
$$;

-- Enable Row Level Security (RLS)
ALTER TABLE public.departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.answer_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.policy_conflicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.feedback ENABLE ROW LEVEL SECURITY;

-- Public read policies for standard academic materials
CREATE POLICY "Public read departments" ON public.departments FOR SELECT USING (true);
CREATE POLICY "Read documents" ON public.documents FOR SELECT USING (true);
CREATE POLICY "Read document chunks" ON public.document_chunks FOR SELECT USING (true);

-- User-scoped policies
CREATE POLICY "Users access own profile" ON public.profiles FOR ALL USING (auth.uid() = id);
CREATE POLICY "Users access own conversations" ON public.conversations FOR ALL USING (auth.uid() = user_id);
