# CampusMind AI — Architecture Specification

## 1. System Overview

CampusMind AI is an enterprise-grade agentic college knowledge intelligence platform. It bridges the gap between institutional documents (academic regulations, examination rules, placement policies, circulars) and students, faculty, and administrators through evidence-grounded, multi-document retrieval and verification.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Next.js Frontend (App Router)                   │
│  - Landing Page     - AI Chat with Citations    - Evidence Viewer      │
│  - Document Hub     - Admin & Ingestion Monitor - Policy Comparison    │
│  - Evaluation Lab   - Role-Based Portals (Student/Faculty/Admin)       │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTPS / REST / SSE
┌───────────────────────────────────▼────────────────────────────────────┐
│                        FastAPI Backend Engine                          │
│                                                                        │
│  ┌───────────────────────┐  ┌────────────────────────────────────────┐ │
│  │   Security & Auth     │  │          Ingestion Pipeline            │ │
│  │  - Supabase JWT Auth  │  │  - Multi-Format Parser (PDF, DOCX, CSV)│ │
│  │  - RBAC & Scope Guard │  │  - Table Extraction & OCR Fallback     │ │
│  │  - Input Validation   │  │  - Structural Chunking + Provenance    │ │
│  └───────────────────────┘  └────────────────────────────────────────┘ │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │               LangGraph Multi-Agent Orchestration                │  │
│  │                                                                  │  │
│  │  [User Query] ──► [Query Understanding Agent]                   │  │
│  │                          │                                       │  │
│  │                   [Query Planning Agent]                         │  │
│  │                          │                                       │  │
│  │                   [Retrieval Worker]                             │  │
│  │             (Vector + Full-Text + RRF Fusion)                    │  │
│  │                          │                                       │  │
│  │                   [Reranking Engine]                             │  │
│  │                          │                                       │  │
│  │                   [Reasoning Agent]                              │  │
│  │             (Multi-hop, cross-doc synthesis)                     │  │
│  │                          │                                       │  │
│  │                 [Policy Comparison Agent]                        │  │
│  │             (Contradiction & version checks)                     │  │
│  │                          │                                       │  │
│  │                   [Verification Agent]                           │  │
│  │             (Claim-level citation checking)                      │  │
│  │                          │                                       │  │
│  │                   [Response Composer] ──► [Verified Output]      │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│                     Database & Infrastructure                          │
│  - Supabase PostgreSQL (Core relational tables, RLS)                   │
│  - pgvector (High-dimensional semantic embeddings)                     │
│  - PostgreSQL Full-Text Search (Lexical bm25-equivalent indexing)      │
│  - Supabase Storage (Private document vaults with signed URLs)         │
│  - AI Providers: Google Gemini (Generation & Embeddings), Local/BGE    │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Agentic Workflow (LangGraph)

The orchestration engine uses LangGraph to construct a deterministic, auditable state graph:

1. **Query Understanding Agent**:
   - Parses user query, detects linguistic entities, temporal references, document category hints, and multi-intent queries.
2. **Query Planning Agent**:
   - Deconstructs complex queries into atomic retrieval sub-queries.
   - Decides whether single-hop or iterative multi-hop retrieval is necessary.
3. **Retrieval Worker**:
   - Executes pgvector cosine similarity search.
   - Executes PostgreSQL tsvector text search.
   - Merges results via Reciprocal Rank Fusion (RRF):
     $$\text{RRF Score}(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$
4. **Reranking Engine**:
   - Cross-encoder reranking to accurately score chunk relevance to the query.
5. **Reasoning Agent**:
   - Synthesizes findings across distinct documents (e.g., Attendance Policy + Placement Criteria).
   - Identifies whether requirements conflict or refer to different academic cohorts.
6. **Policy Comparison & Supersession Agent**:
   - Detects divergent rules between documents of differing academic years or revisions.
   - Flags unconfirmed supersessions for administrative review.
7. **Verification Agent**:
   - Checks every factual claim against retrieved chunks.
   - If evidence is absent, triggers abstention: *"I couldn't find sufficient information in the available college documents to answer this reliably."*
8. **Response Composer**:
   - Formats final response with markdown and explicit, verified citation cards:
     `Source: [Document Title], Page [X], Section [Y]`.

---

## 3. Database Schema Design (PostgreSQL + pgvector)

- **`departments`**: Academic and administrative departments (`id`, `name`, `code`, `created_at`).
- **`profiles`**: User profiles with institutional roles (`student`, `faculty`, `department_admin`, `super_admin`).
- **`documents`**: Document metadata, lifecycle state (`uploaded`, `processing`, `indexed`, `failed`, `archived`), checksum, department, academic year, version.
- **`document_chunks`**: Fine-grained chunks with page numbers, section titles, token counts, JSON metadata, and `embedding vector(768)`.
- **`conversations` & `messages`**: Multi-turn chat persistence with role, answer status, and latency metrics.
- **`answer_evidence`**: Traceable links between generated messages and the exact `document_chunks` cited.
- **`policy_conflicts`**: Discrepancies flagged by the reasoning engine (`document_id_a`, `document_id_b`, conflict description, review status).
- **`feedback`**: User feedback ratings and qualitative commentary.
- **`evaluation_runs` & `evaluation_results`**: Benchmark metrics (Recall@K, MRR, Faithfulness, Citation Precision).

---

## 4. Security & Access Control

- **Row Level Security (RLS)**: Enforced directly at the database layer.
- **Role-Based Access Control (RBAC)**: Backend verification of user identity via Supabase JWT.
- **Prompt Injection Defense**: Uploaded documents are treated strictly as passive evidence; system instructions cannot be overwritten by document text.
- **Private Storage**: Original documents reside in access-restricted buckets; users view authorized pages via temporary signed URLs.
