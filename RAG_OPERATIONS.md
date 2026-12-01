# RAG operations

## Provider and retrieval configuration

- **Embeddings:** Gemini `models/gemini-embedding-001`, kept at 768 dimensions for compatibility with existing pgvector rows. Do not change the model or dimension without an explicit migration and re-embedding plan.
- **Answer generation:** Groq `llama-3.3-70b-versatile` by default. Set `GROQ_MODEL` to change it. Groq is called through the supported Python SDK with a 25 second timeout and two bounded retries by default.
- **OCR:** Local RapidOCR is preferred when installed. Groq vision uses `GROQ_VISION_MODEL`; Gemini OCR uses `GEMINI_OCR_MODEL` as a fallback. These settings do not change embedding generation.
- **Retrieval:** query planning, semantic and keyword search, rank-based RRF, lightweight lexical reranking, complete-chunk context selection, Groq generation, and claim-level evidence checks.

The custom reranker produces ranking scores, not probabilities. The pipeline does not filter results with a numeric score cutoff. It removes duplicate and empty chunks, then limits the ranked set and model context by configured count and token budgets.

## Environment variables

Required for production:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string, including the Supabase database credentials. |
| `GEMINI_API_KEY` | Existing Gemini document and query embedding calls. |
| `GROQ_API_KEY` | Groq answer generation; stays on the backend. |
| `JWT_SECRET` | Backend session token signing. |
| `SUPABASE_URL` | Supabase project URL for storage and related services. |
| `SUPABASE_ANON_KEY` | Supabase public project key, used server-side by current backend services. |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase administrative storage access; keep secret. |

Optional settings and defaults are listed in [`.env.example`](.env.example). In particular, `GROQ_MODEL` defaults to `llama-3.3-70b-versatile`, `GROQ_TIMEOUT_SECONDS` to `25`, `GROQ_MAX_RETRIES` to `2`, and `RAG_CONTEXT_BUDGET_TOKENS` to `12000`. If Groq is unavailable or unconfigured, the backend falls back to complete source excerpts with citations; it does not fall back to Gemini answer generation. In production, missing or failing Gemini embeddings produce a clear error instead of silently generating incompatible local vectors.

The Render blueprint declares `GROQ_API_KEY` as a secret (`sync: false`). Add its value in the Render service environment. Also configure the database, Supabase keys, `GEMINI_API_KEY`, and a strong `JWT_SECRET`. No model credential belongs in the frontend environment.

## Local setup and tests

From the repository root in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
# Edit .env with database, Supabase, Gemini, Groq, and JWT values.
python -m pytest backend/tests -q
uvicorn app.main:app --reload --app-dir backend
```

Run the 30-question evaluation against the configured, already indexed database:

```powershell
python evaluation/scripts/run_eval.py
```

For a safe, isolated offline evaluation using only the checked-in synthetic sample documents, use an in-memory SQLite database. This does not write to Supabase or call Gemini/Groq:

```powershell
python evaluation/scripts/run_eval.py --database-url sqlite:///:memory: --seed-samples --offline
```

The report is written to a timestamped JSON file in `evaluation/reports/`. The labels in `evaluation/datasets/rag_accuracy_30.json` describe the checked-in sample corpus. Several requested student-service details are absent from those four sample documents, so the expected behavior for those cases is abstention. Update the relevance and answer labels when evaluating a different institutional corpus. Answer correctness uses the dataset's labelled required facts; retrieval metrics use its labelled relevant document titles; no metric is prefilled in the script.

## Debugging

Backend logs use `[RAG]`, `[RETRIEVAL]`, `[RRF]`, `[RERANK]`, `[CONTEXT]`, `[GROQ]`, and `[VERIFICATION]` prefixes. Queries are redacted for common contact details and student IDs. Context logs include chunk/document IDs, page, section, character count, and a content hash so the exact source chunks can be traced without logging their text. Provider errors log the error type and status code, not request headers or exception bodies.

If answers omit a relevant passage, inspect vector and keyword ranks, RRF ranks, reranker scores, and the final context chunk IDs. If a requested detail is absent from those chunks, the assistant should say so rather than infer the value.
