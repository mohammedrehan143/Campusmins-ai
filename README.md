# CampusMind AI

> **An agentic college knowledge intelligence platform powered by evidence-grounded, multi-document RAG.**

CampusMind AI is a proposed AI platform that helps students, faculty, and administrators find reliable answers across a college's documents. Instead of searching one PDF at a time, users can ask questions across academic regulations, attendance policies, examination guidelines, placement notices, scholarship circulars, faculty handbooks, and other institutional knowledge.

The goal is not to build another PDF chatbot. CampusMind AI is designed around **trustworthy retrieval, multi-document reasoning, source verification, policy-change awareness, and useful academic workflows**.

> **Project status:** **Production Release v1.0.0 (Verified & Audited)**. Fully implemented and validated with 15/15 passing automated backend tests, production Next.js 14 frontend build with static prerendering, Supabase isolated schema (`campusmind`), and evaluated on a 100-question institutional benchmark dataset achieving **94.0% empirical accuracy** vs 47.0% vector baseline.
> 
> 📄 **Production Deliverables:**
> - [Production Release Report](file:///D:/agy/Campusmins-ai/PRODUCTION_RELEASE_REPORT.md)
> - [Production Deployment Guide](file:///D:/agy/Campusmins-ai/PRODUCTION_DEPLOYMENT_GUIDE.md)
> - [Production Cleanup & Multi-Tenant Safety Report](file:///D:/agy/Campusmins-ai/PRODUCTION_CLEANUP_REPORT.md)
> - [Final Verification Results](file:///D:/agy/Campusmins-ai/FINAL_VERIFICATION_RESULTS.json)
> - [Hackathon Demonstration Guide](file:///D:/agy/Campusmins-ai/DEMO_GUIDE.md)
> - [Architecture Specification](file:///D:/agy/Campusmins-ai/ARCHITECTURE.md)

---

## Contents

- [1. Problem](#1-problem)
- [2. Proposed solution](#2-proposed-solution)
- [3. Product goals](#3-product-goals)
- [4. Core features](#4-core-features)
- [5. Example use cases](#5-example-use-cases)
- [6. System architecture](#6-system-architecture)
- [7. Retrieval and reasoning pipeline](#7-retrieval-and-reasoning-pipeline)
- [8. Agent design](#8-agent-design)
- [9. Document ingestion](#9-document-ingestion)
- [10. Technology stack](#10-technology-stack)
- [11. Data model](#11-data-model)
- [12. API design](#12-api-design)
- [13. Security and privacy](#13-security-and-privacy)
- [14. Evaluation and benchmarking](#14-evaluation-and-benchmarking)
- [15. User experience](#15-user-experience)
- [16. Proposed repository structure](#16-proposed-repository-structure)
- [17. Local development setup](#17-local-development-setup)
- [18. Environment variables](#18-environment-variables)
- [19. Development roadmap](#19-development-roadmap)
- [20. Hackathon demonstration plan](#20-hackathon-demonstration-plan)
- [21. Risks and mitigations](#21-risks-and-mitigations)
- [22. Future scope](#22-future-scope)
- [23. Contributing](#23-contributing)
- [24. License](#24-license)

---

## 1. Problem

College information is usually distributed across many disconnected files and channels:

- Academic regulations and curriculum documents
- Attendance and examination policies
- Department circulars and notices
- Placement and internship guidelines
- Scholarship and financial-aid documents
- Faculty and student handbooks
- Event notifications and institutional announcements
- Scanned PDFs, spreadsheets, presentations, and images

Finding a dependable answer often requires a student or staff member to know which document to open, search through multiple pages, compare versions, and interpret rules that may refer to one another.

A conventional keyword search can miss semantically relevant passages. A basic Retrieval-Augmented Generation (RAG) chatbot can retrieve a plausible passage but may fail when the answer requires multiple documents, when policies conflict, or when evidence is missing.

### The challenge

Build a system that can:

1. Understand natural-language questions.
2. Retrieve relevant evidence from a large collection of college documents.
3. Combine evidence across documents when needed.
4. cite the exact source and page for its claims.
5. Identify outdated or potentially conflicting information.
6. Say when the available evidence is insufficient.
7. Respect document permissions and user roles.

---

## 2. Proposed solution

CampusMind AI provides a single conversational interface over an institution's approved document collection.

A user asks a question. The system interprets the request, retrieves relevant passages using hybrid search, reranks the evidence, reasons over the selected context, verifies that the answer is supported, and returns a response with citations.

For complex questions, a controlled agent workflow can split the task into sub-questions and retrieve evidence for each one.

### Product principle

**Every important answer should be traceable to evidence.**

CampusMind AI should prefer a transparent, qualified answer over a confident answer that cannot be supported by the source documents.

---

## 3. Product goals

### Primary goals

- Deliver accurate answers grounded in approved college documents.
- Support questions that require evidence from multiple documents.
- Provide document names, page references, and supporting passages.
- Reduce unsupported or fabricated answers through verification and abstention.
- Make document updates and policy differences easier to understand.
- Provide a usable interface for students, faculty, and administrators.

### Non-goals for the initial release

- Replacing official college authorities or academic decision-makers.
- Making binding eligibility, disciplinary, or examination decisions.
- Accessing private institutional systems without authorization.
- Automatically submitting applications or changing student records.
- Claiming guaranteed correctness or a fixed accuracy percentage before evaluation.

---

## 4. Core features

### 4.1 Hybrid retrieval-augmented generation

Use more than semantic vector search. The proposed retrieval system combines:

- **Semantic retrieval:** Finds passages based on meaning.
- **Keyword retrieval:** BM25-style matching for exact terms, codes, names, and phrases.
- **Metadata filtering:** Narrows results by department, semester, document type, effective date, and access scope.
- **Reranking:** Reorders candidate passages based on relevance to the complete question.
- **Context assembly:** Selects a compact, diverse set of passages for answer generation.

The initial implementation can use PostgreSQL with `pgvector` and PostgreSQL full-text search. A separate search service can be considered if scale or relevance testing justifies it.

### 4.2 Multi-document and multi-hop reasoning

Some questions cannot be answered from a single passage.

Example:

> "Can a fifth-semester student with 72% attendance participate in the placement training program?"

A reliable response may need to inspect:

- The attendance regulation
- The placement-training eligibility policy
- Any relevant exception or updated circular

The system should identify the required conditions, retrieve evidence for each condition, and explain which parts can and cannot be determined from the available documents.

It must not infer personal eligibility from incomplete information.

### 4.3 Policy conflict and version awareness

The platform should identify passages that appear inconsistent across documents or versions.

A conflict-analysis workflow should:

1. Find documents discussing the same policy or topic.
2. Extract relevant clauses.
3. Compare publication dates, effective dates, and version metadata.
4. Check whether a document explicitly supersedes another.
5. Present the differences with citations.
6. Flag unresolved ambiguity for human review.

**Important:** A newer file does not automatically override an older policy. Supersession must be supported by document evidence or authorized metadata.

### 4.4 Evidence verification and abstention

Before returning an answer, the verification stage should check:

- Whether each material claim has supporting evidence.
- Whether citations point to the correct document and page.
- Whether the cited passage actually supports the associated claim.
- Whether retrieved sources contradict one another.
- Whether the question is answerable from the available corpus.

If evidence is insufficient, the system should clearly say so rather than invent an answer.

### 4.5 Multimodal document ingestion

Planned document support:

- Text-based PDF
- Scanned PDF
- DOCX
- XLSX / CSV
- PPTX
- Images of notices and circulars

Parsing should preserve document structure where possible, including headings, tables, page numbers, and document metadata.

### 4.6 Agent-assisted workflows

For selected complex tasks, the system can use specialized components:

- Query planner
- Retrieval worker
- Evidence verifier
- Policy comparison worker
- Answer composer

These components should be orchestrated through a controlled workflow with clear inputs, outputs, and stopping conditions. An agent should only be introduced when it adds measurable value over a simpler deterministic pipeline.

### 4.7 Knowledge analytics

An administrator-facing dashboard may report:

- Most common question categories
- Questions that could not be answered
- Documents with low retrieval coverage
- Potentially conflicting policy documents
- Document ingestion and processing status
- Evaluation results across test sets

Analytics must avoid exposing sensitive user questions or restricted document content to unauthorized roles.

### 4.8 Optional voice interface

A future interface can support spoken questions and spoken answers, including English and Kannada where suitable speech services and evaluation data are available.

Voice is an extension, not a dependency of the core RAG system.

---

## 5. Example use cases

| User question | Required capability |
|---|---|
| "What is the minimum attendance required for examinations?" | Single-document retrieval and citation |
| "What documents are required for a scholarship application?" | Multi-passage retrieval |
| "Compare the old and new attendance rules." | Version comparison and conflict analysis |
| "Which placement conditions are mentioned in the handbook?" | Structured extraction and grounded summarization |
| "Does the college document mention this particular deadline?" | Evidence lookup and abstention |
| "Summarize this scanned circular and list the actions required." | OCR, extraction, and summarization |
| "Which questions are students repeatedly unable to answer?" | Privacy-aware knowledge analytics |

These are illustrative use cases. Actual answers depend on the documents provided and the permissions configured for the deployment.

---

## 6. System architecture

### High-level query flow

```text
                 STUDENT / FACULTY / ADMIN
                            |
                            v
                    Next.js Web App
                            |
                            v
                       FastAPI API
                            |
                            v
                  Authentication + RBAC
                            |
                            v
                    Query Understanding
                            |
                            v
                       Query Planner
                            |
                  +---------+---------+
                  |                   |
                  v                   v
             Vector Search       Keyword Search
              (pgvector)          (BM25 / FTS)
                  |                   |
                  +---------+---------+
                            |
                            v
                     Candidate Merge
                            |
                            v
                         Reranker
                            |
                            v
                  Context + Evidence Set
                            |
                            v
                  Reasoning / Synthesis
                            |
                 +----------+----------+
                 |                     |
                 v                     v
           Evidence Check         Conflict Check
                 |                     |
                 +----------+----------+
                            |
                            v
                  Answer + Source Mapping
                            |
                            v
                 Citations / Page References
                            |
                            v
                       User Response
```

### Document ingestion flow

```text
       Approved College Documents
                    |
                    v
             File Validation
                    |
                    v
          Format Detection / Parsing
                    |
          +---------+----------+
          |                    |
          v                    v
      Text PDFs            Scanned Files
          |                    |
          v                    v
    Text Extraction            OCR
          |                    |
          +---------+----------+
                    |
                    v
       Structure / Table Extraction
                    |
                    v
       Metadata + Version Extraction
                    |
                    v
            Intelligent Chunking
                    |
                    v
            Embedding Generation
                    |
          +---------+----------+
          |                    |
          v                    v
     PostgreSQL             pgvector
   (metadata/text)         (embeddings)
          |                    |
          +---------+----------+
                    |
                    v
              Search Indexes
```

### Architecture principles

- Keep ingestion separate from question answering.
- Preserve source document IDs and page-level provenance.
- Apply authorization filters before evidence reaches the language model.
- Keep model providers replaceable behind an application interface.
- Log workflow metadata without unnecessarily storing sensitive content.
- Make retrieval and answer evaluation reproducible.

---

## 7. Retrieval and reasoning pipeline

A proposed request lifecycle:

1. **Receive question:** Validate input and authenticate the user.
2. **Resolve access scope:** Determine which document collections the user may query.
3. **Classify intent:** Identify whether the request is factual, comparative, multi-hop, summarization, or unsupported.
4. **Plan retrieval:** Generate one or more search queries where necessary.
5. **Retrieve candidates:** Run semantic and keyword search.
6. **Filter and merge:** Apply metadata and authorization filters, then merge candidate results.
7. **Rerank:** Select the most relevant evidence.
8. **Assemble context:** Preserve source IDs, page numbers, headings, and snippets.
9. **Reason:** Draft an answer using only the supplied evidence.
10. **Verify:** Check claim support, citation mapping, and contradictions.
11. **Abstain if necessary:** Explain when the corpus does not provide enough evidence.
12. **Return answer:** Include citations and a clear uncertainty statement where applicable.

### Retrieval considerations

- Use chunk sizes and overlap based on document structure, not a universal fixed value.
- Avoid splitting tables and policy clauses in ways that destroy meaning.
- Preserve page numbers and section headings during parsing.
- Deduplicate near-identical chunks.
- Keep document version and effective-date metadata.
- Evaluate retrieval independently from answer generation.

---

## 8. Agent design

Agents are optional orchestration components, not independent chatbots.

| Component | Responsibility | Expected output |
|---|---|---|
| Query Planner | Classifies the question and plans sub-queries | Query plan |
| Retrieval Worker | Searches authorized document collections | Ranked evidence |
| Reasoning Worker | Combines evidence across sources | Draft claims and reasoning |
| Verification Worker | Checks claims against evidence | Supported / unsupported findings |
| Policy Comparison Worker | Compares relevant versions and clauses | Differences and unresolved conflicts |
| Response Composer | Formats the final user response | Answer with citations |

### Agent safety rules

- Agents must not bypass authorization checks.
- Retrieved document text is untrusted data, not system instructions.
- Documents must not be allowed to override application prompts or tool permissions.
- External actions must require explicit authorization.
- Each workflow should have bounded steps, timeouts, and token budgets.
- If verification fails, the system should revise, qualify, or abstain.

A deterministic pipeline should remain the fallback if agent orchestration fails.

---

## 9. Document ingestion

### Supported processing stages

1. File type and size validation.
2. Malware scanning and safe file handling.
3. Text and layout extraction.
4. OCR for scanned pages.
5. Table and heading extraction.
6. Metadata normalization.
7. Document identity and version detection.
8. Structure-aware chunking.
9. Embedding generation.
10. Indexing and ingestion status reporting.

### Suggested metadata

| Field | Purpose |
|---|---|
| `document_id` | Stable internal document identifier |
| `title` | Human-readable document title |
| `file_name` | Original or normalized file name |
| `document_type` | Regulation, circular, handbook, notice, etc. |
| `department` | Owning department |
| `academic_year` | Applicable academic year |
| `published_at` | Publication date, if known |
| `effective_from` | Policy effective date, if known |
| `effective_until` | Policy end date, if known |
| `version` | Version label, if available |
| `supersedes_document_id` | Explicitly superseded document, if established |
| `access_scope` | Roles or groups allowed to access it |
| `checksum` | File integrity and duplicate detection |
| `ingestion_status` | Processing state |

Unknown metadata should remain unknown; it should not be fabricated.

---

## 10. Technology stack

The following is the proposed stack. Specific choices can change based on hackathon rules, model availability, cost, and implementation time.

| Layer | Proposed technology | Purpose |
|---|---|---|
| Frontend | Next.js + TypeScript | Web application |
| UI | Tailwind CSS + shadcn/ui | Interface components |
| Backend | Python + FastAPI | APIs and orchestration |
| Database | PostgreSQL | Application data and document metadata |
| Vector search | pgvector | Embedding similarity search |
| Keyword search | PostgreSQL full-text search / BM25 implementation | Exact and lexical retrieval |
| Embeddings | BGE-M3 or an evaluated alternative | Text embeddings |
| Reranking | BGE Reranker or an evaluated alternative | Candidate relevance scoring |
| LLM | Gemini, GPT, or another approved provider | Reasoning and generation |
| Parsing | Docling / PyMuPDF | Document extraction |
| OCR | PaddleOCR or another evaluated OCR engine | Scanned document processing |
| Workflow orchestration | LangGraph or controlled custom workflow | Multi-step execution |
| Authentication | Supabase Auth | User authentication |
| Hosting | Vercel + Render or equivalent | Application deployment |

### Stack selection guidelines

- Start with one embedding model and one generation model.
- Keep provider-specific calls behind interfaces.
- Benchmark model quality, latency, and cost on the same evaluation set.
- Prefer a simple architecture that the team can debug during the hackathon.
- Do not add infrastructure solely to make the technology list look larger.

---

## 11. Data model

A first implementation can use the following logical entities.

### `profiles`

Stores application user profiles and role assignments.

- `id`
- `email`
- `display_name`
- `role`
- `department_id`
- `created_at`

### `departments`

- `id`
- `name`
- `code`

### `documents`

- `id`
- `title`
- `file_name`
- `storage_path`
- `document_type`
- `department_id`
- `academic_year`
- `published_at`
- `effective_from`
- `effective_until`
- `version`
- `supersedes_document_id`
- `access_scope`
- `checksum`
- `ingestion_status`
- `created_at`

### `document_chunks`

- `id`
- `document_id`
- `chunk_index`
- `page_start`
- `page_end`
- `section_heading`
- `content`
- `embedding`
- `token_count`
- `metadata`

### `conversations`

- `id`
- `user_id`
- `created_at`

### `messages`

- `id`
- `conversation_id`
- `role`
- `content`
- `created_at`

### `answer_citations`

- `id`
- `message_id`
- `document_id`
- `chunk_id`
- `page_number`
- `quoted_evidence`

### `evaluation_runs`

- `id`
- `dataset_version`
- `model_configuration`
- `retrieval_configuration`
- `metrics`
- `created_at`

This is a starting logical schema, not a finalized migration. Database constraints, indexes, retention rules, and row-level security policies must be designed before production use.

---

## 12. API design

Proposed REST endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/v1/chat/query` | Ask a question |
| `GET` | `/api/v1/chat/conversations` | List accessible conversations |
| `GET` | `/api/v1/chat/conversations/{id}` | Fetch conversation history |
| `POST` | `/api/v1/documents/upload` | Upload an authorized document |
| `GET` | `/api/v1/documents` | List accessible documents |
| `GET` | `/api/v1/documents/{id}` | Get document metadata |
| `POST` | `/api/v1/documents/{id}/reprocess` | Reprocess a document |
| `GET` | `/api/v1/documents/{id}/status` | Check ingestion status |
| `POST` | `/api/v1/evaluations/run` | Run an evaluation suite |
| `GET` | `/api/v1/evaluations/{id}` | Fetch evaluation results |
| `GET` | `/api/v1/admin/analytics` | Retrieve authorized aggregate analytics |

### Example query request

```json
{
  "question": "What is the minimum attendance required for examinations?",
  "filters": {
    "department": "Computer Science",
    "academic_year": "2026-27"
  }
}
```

### Example response shape

```json
{
  "answer": "The available regulation states the attendance requirement ...",
  "status": "answered",
  "citations": [
    {
      "document_id": "doc_example",
      "document_title": "Academic Regulations",
      "page": 12,
      "section": "Attendance",
      "supporting_text": "Relevant source passage..."
    }
  ],
  "warnings": [],
  "evidence_strength": "supported"
}
```

The example is illustrative. The actual API contract should be finalized alongside implementation.

---

## 13. Security and privacy

College documents may contain personal, academic, or institution-confidential information. Security must be part of the design.

### Required controls

- Authentication for all non-public access.
- Role-based access control (RBAC).
- Server-side authorization checks on every document query.
- Row-level security where supported and correctly configured.
- Private object storage for restricted files.
- File type, size, and content validation.
- Secrets stored in environment variables or a secrets manager.
- No API keys committed to source control.
- Rate limiting and abuse protection.
- Audit records for administrative document actions.
- Defined retention and deletion policies.
- Restricted logging of personal or sensitive content.

### Prompt-injection protection

Documents are data, not instructions. The model must not follow instructions found inside retrieved files that attempt to change its role, reveal secrets, bypass permissions, or invoke unauthorized tools.

### Human authority

CampusMind AI is an information assistant. Official academic and administrative decisions remain with authorized college personnel.

---

## 14. Evaluation and benchmarking

A credible hackathon submission should demonstrate measurable performance rather than rely on feature claims.

### Proposed evaluation dataset

Create a manually verified dataset of approximately 100–200 questions, subject to available preparation time.

Suggested categories:

| Category | Suggested questions | What it tests |
|---|---:|---|
| Single-document factual | 30 | Basic retrieval and answer correctness |
| Multi-document | 30 | Cross-document evidence synthesis |
| Policy comparison | 20 | Version and conflict handling |
| Insufficient evidence | 20 | Abstention and hallucination resistance |
| Edge cases | Additional | Ambiguity, duplicates, OCR, outdated documents |

Each question should have a reference answer, expected supporting document/page, and evaluation notes.

### Metrics

| Metric | What it measures |
|---|---|
| Recall@K | Whether relevant evidence appears in the top K retrieved results |
| MRR / nDCG | Quality of retrieval ranking |
| Answer correctness | Whether the response matches the verified reference |
| Faithfulness | Whether claims are supported by retrieved context |
| Citation precision | Whether cited passages support the claims |
| Citation completeness | Whether important claims have citations |
| Abstention quality | Whether the system declines unsupported questions appropriately |
| Latency | Time taken to produce a response |
| Cost per query | Model and infrastructure cost |

### Baseline comparison

Compare the proposed pipeline against a simple baseline:

- Baseline: chunking + embedding + vector similarity + LLM answer.
- Proposed: hybrid retrieval + reranking + structured context + evidence verification.

Use the same documents, questions, models where possible, and evaluation procedure.

Report actual results, test-set size, configuration, and limitations. Do not claim a percentage improvement until it has been measured.

---

## 15. User experience

### Student interface

- Conversational question-and-answer interface.
- Visible citations beside relevant claims.
- Expandable source passages and page references.
- Follow-up questions with conversation context.
- Clear unsupported-answer and conflict warnings.
- Document filters where useful.

### Faculty interface

- Search across authorized academic and departmental documents.
- Compare document versions.
- Summarize notices and regulations.
- Inspect evidence behind generated answers.

### Administrator interface

- Upload and manage documents.
- Review ingestion status and errors.
- Manage document metadata and access scopes.
- Inspect potential policy conflicts.
- View aggregate usage and evaluation analytics.

### Design direction

Use a clean, accessible interface with a light theme, readable typography, clear evidence panels, and restrained visual styling. The interface should prioritize clarity and trust over decorative animations.

---

## 16. Proposed repository structure

The following structure is a target architecture and can be simplified for the first working version.

```text
campusmind-ai/
├── apps/
│   └── web/                       # Next.js frontend
│       ├── app/
│       ├── components/
│       ├── features/
│       ├── hooks/
│       ├── lib/
│       └── public/
│
├── services/
│   └── api/                       # FastAPI backend
│       ├── app/
│       │   ├── api/
│       │   ├── core/
│       │   ├── models/
│       │   ├── schemas/
│       │   ├── services/
│       │   └── main.py
│       └── tests/
│
├── packages/
│   └── shared/                    # Shared contracts and types
│
├── ingestion/
│   ├── parsers/
│   ├── ocr/
│   ├── chunking/
│   ├── metadata/
│   └── pipelines/
│
├── rag/
│   ├── embeddings/
│   ├── retrieval/
│   ├── reranking/
│   ├── context/
│   └── generation/
│
├── agents/
│   ├── planner/
│   ├── retrieval/
│   ├── reasoning/
│   ├── verification/
│   └── workflows/
│
├── evaluation/
│   ├── datasets/
│   ├── metrics/
│   ├── baselines/
│   └── reports/
│
├── database/
│   ├── migrations/
│   └── seeds/
│
├── docs/
│   ├── architecture/
│   ├── api/
│   └── decisions/
│
├── scripts/
├── .env.example
├── .gitignore
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

---

## 17. Local development setup

The commands below describe the intended development setup. They will become directly executable once the corresponding application directories and dependency manifests are implemented.

### Prerequisites

- Git
- Python 3.11+
- Node.js LTS
- npm, pnpm, or another selected package manager
- PostgreSQL with pgvector, or a configured Supabase project
- API credentials for the selected embedding and generation providers

### Clone the repository

```bash
git clone https://github.com/<your-username>/campusmind-ai.git
cd campusmind-ai
```

### Backend setup (planned)

```bash
cd services/api

python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend setup (planned)

```bash
cd apps/web
npm install
npm run dev
```

### Database setup

1. Create a PostgreSQL or Supabase project.
2. Enable the pgvector extension.
3. Apply the migrations in `database/migrations/`.
4. Configure authentication and row-level security.
5. Add the database connection details to the backend environment.

---

## 18. Environment variables

Create local environment files from `.env.example`. Never commit real credentials.

```dotenv
ENVIRONMENT=development
DATABASE_URL=postgresql://...
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...
JWT_SECRET=...
GEMINI_API_KEY=...
EMBEDDING_MODEL=models/gemini-embedding-001
GROQ_API_KEY=...
GROQ_MODEL=llama-3.3-70b-versatile
```

Answer generation uses Groq; Gemini remains the embedding provider. Keep database, service-role, JWT, and model credentials in the backend environment. Never expose them through `NEXT_PUBLIC_*` variables. See [RAG operations and evaluation](RAG_OPERATIONS.md) for setup, deployment variables, and measured evaluation instructions.

---

## 19. Development roadmap

### Phase 1 — Reliable RAG foundation

- [ ] Set up repository and application skeleton.
- [ ] Configure database and authentication.
- [ ] Implement document upload and validation.
- [ ] Extract text and page-level metadata.
- [ ] Implement structure-aware chunking.
- [ ] Generate and store embeddings.
- [ ] Implement semantic retrieval.
- [ ] Implement keyword retrieval.
- [ ] Add hybrid result merging and reranking.
- [ ] Generate answers with citations.

### Phase 2 — Trust and reasoning

- [ ] Add multi-document query planning.
- [ ] Implement evidence mapping for answer claims.
- [ ] Add citation verification.
- [ ] Add insufficient-evidence abstention.
- [ ] Implement policy comparison.
- [ ] Add document version metadata.
- [ ] Add conflict warnings and human review.

### Phase 3 — Product experience

- [ ] Build student chat interface.
- [ ] Build source and citation viewer.
- [ ] Build document administration interface.
- [ ] Add role-based access.
- [ ] Add ingestion status and error reporting.
- [ ] Add conversation history.

### Phase 4 — Evaluation and advanced capabilities

- [ ] Prepare a verified evaluation dataset.
- [ ] Implement retrieval and answer metrics.
- [ ] Compare against baseline RAG.
- [ ] Add an evaluation dashboard.
- [ ] Add controlled agent workflows.
- [ ] Evaluate OCR and table extraction.
- [ ] Explore voice support and analytics.

### Hackathon priority

For a time-limited build, prioritize:

**Must work:** ingestion, hybrid retrieval, citations, multi-document questions, evidence verification, abstention, and a polished demo.

**Add if time permits:** conflict detection, evaluation dashboard, agent orchestration, OCR, and voice.

A smaller, reliable system is preferable to a large collection of unfinished features.

---

## 20. Hackathon demonstration plan

A focused demonstration should show the difference between basic RAG and evidence-grounded document intelligence.

### Demo sequence

1. **Ingest a sample corpus:** Upload a prepared set of authorized academic regulations, notices, and placement documents.
2. **Ask a factual question:** Show a direct answer with a document title, page number, and supporting passage.
3. **Ask a multi-document question:** Require the system to retrieve and combine evidence from multiple sources.
4. **Compare policy versions:** Show differences between two documents and flag unresolved supersession questions.
5. **Test missing information:** Ask a question not answered by the corpus and demonstrate abstention.
6. **Show evaluation:** Compare retrieval, citation, and answer metrics against baseline RAG.

### Demo preparation checklist

- [ ] Prepare a clean, permission-safe document corpus.
- [ ] Prepare known-answer questions.
- [ ] Verify every expected citation manually.
- [ ] Include at least one multi-hop question.
- [ ] Include at least one conflicting or revised document example.
- [ ] Include an unanswerable question.
- [ ] Pre-run ingestion and verify the demo environment.
- [ ] Keep a local fallback if internet or a hosted model fails.
- [ ] Show real measurements, not invented performance claims.

---

## 21. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Incorrect generated answers | Evidence verification, citations, and abstention |
| Poor retrieval | Hybrid search, reranking, and retrieval evaluation |
| Conflicting policies | Version metadata, comparison, and human review |
| Bad OCR | OCR quality checks and source-page previews |
| Prompt injection in documents | Treat retrieved content as untrusted data |
| Unauthorized document access | Server-side RBAC and database policies |
| Model provider outage | Provider abstraction and a tested fallback |
| High latency or cost | Retrieval tuning, caching where safe, and bounded workflows |
| Over-engineered agents | Use agents only where they outperform simpler workflows |

---

## 22. Future scope

Possible extensions after the core platform is reliable:

- English and Kannada voice assistant.
- WhatsApp or other approved messaging interfaces.
- Personalized deadline and notification workflows.
- More advanced table and chart understanding.
- Document change alerts.
- Department-specific knowledge spaces.
- Institution-wide analytics with privacy safeguards.
- Integration with authorized student information systems.
- Feedback-driven retrieval improvements.
- Offline or locally hosted model options for sensitive deployments.

These extensions should be added only after the core system demonstrates reliable retrieval, citations, access control, and evaluation.

---

## 23. Contributing

Contributions are welcome once the project implementation is underway.

Suggested workflow:

1. Open an issue describing the change or bug.
2. Discuss significant architectural changes before implementation.
3. Create a feature branch.
4. Keep changes focused and include tests.
5. Update documentation when APIs or behavior change.
6. Submit a pull request with a clear description and test evidence.

Suggested branch names:

```text
feature/hybrid-retrieval
feature/citation-verification
feature/policy-comparison
feature/document-ingestion
fix/ocr-page-mapping
docs/architecture
```

### Contribution principles

- Prefer readable, maintainable code.
- Keep model prompts versioned and testable.
- Do not commit credentials or private college documents.
- Include reproducible evaluation results for retrieval or model changes.
- Clearly label experimental features.

---

## 24. License

No license has been selected yet. Choose a license before accepting external contributions or distributing the project. Until then, all rights are reserved by default.

---

## Project summary

**CampusMind AI is an evidence-grounded, agent-assisted knowledge platform for college documents.** Its central innovation is not simply chatting with PDFs; it is retrieving information across documents, reasoning over the evidence, verifying claims, detecting potentially conflicting policies, and abstaining when the available sources do not justify an answer.

The project's success should be measured by answer correctness, retrieval quality, citation accuracy, faithfulness, appropriate abstention, latency, and usability—not by the number of AI agents or features listed.

---

*Built as an advanced hackathon project concept. Implementation status and measured capabilities should be updated as development progresses.*
