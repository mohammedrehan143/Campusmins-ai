# CampusMind AI — Production Deployment Guide

**Target Platform:** Supabase (Database & Storage) + Render (FastAPI Backend) + Vercel (Next.js Frontend)  
**Deployment Model:** Native Multi-Tier (Zero Docker required)  
**Last Updated:** November 30, 2026  

---

## 1. Architecture Overview

```
                      ┌──────────────────────────────────────┐
                      │          End Users / Judges          │
                      └──────────────────┬───────────────────┘
                                         │ HTTPS
                      ┌──────────────────▼───────────────────┐
                      │     Next.js 14 Frontend (Vercel)     │
                      │   - App Router, Static Prerender     │
                      │   - @supabase/supabase-js Auth Sync  │
                      └──────────────┬───────────────────────┘
                                     │ API Requests / Bearer JWT
                      ┌──────────────▼───────────────────────┐
                      │    FastAPI Backend (Render / Cloud)  │
                      │   - 7-Agent LangGraph Workflow       │
                      │   - Hybrid Dense-Sparse RAG Engine   │
                      │   - Sliding-Window Rate Limiting     │
                      └───────┬──────────────────────┬───────┘
                              │                      │
       PostgreSQL + pgvector  │                      │ Document Blobs
                              ▼                      ▼
        ┌───────────────────────────┐      ┌───────────────────────────┐
        │  Supabase Cloud Database  │      │  Supabase Cloud Storage   │
        │  - Schema: campusmind     │      │  - Bucket:                │
        │  - HNSW vector index      │      │    college-documents      │
        │  - Full-Text search GIN   │      │  - Private RLS Access     │
        └───────────────────────────┘      └───────────────────────────┘
```

---

## 2. Tier 1: Supabase Database & Storage Setup

### 2.1 Apply Migration
The database migrations use an isolated schema `campusmind` to prevent collisions with any other applications sharing the database.

1. Open your **Supabase Dashboard** -> **SQL Editor**.
2. Run the migration script located at:
   `supabase/migrations/20260102000000_campusmind_isolated_schema.sql`
3. This creates:
   - Extensions: `uuid-ossp`, `vector`
   - Dedicated schema: `campusmind`
   - All 11 tables under `campusmind.*`
   - HNSW index on `campusmind.document_chunks.embedding`
   - GIN index on `campusmind.document_chunks.tsv`
   - Stored procedure `campusmind.hybrid_search_chunks()`
   - Private bucket `college-documents` in `storage.buckets`
   - Row-Level Security policies

### 2.2 Seed Academic Foundation Data
Run the seed script in the Supabase SQL Editor:
`supabase/seed.sql`
This provisions core departments (CSE, Academic Affairs, Placement Cell, Examination Cell) and initial administrative roles.

---

## 3. Tier 2: Backend Deployment (Render / Railway)

### 3.1 Render Web Service Configuration
1. Log in to [Render.com](https://render.com) and click **New +** -> **Web Service**.
2. Connect the GitHub repository: `mohammedrehan143/Campusmins-ai`.
3. Set the following build and run settings:
   - **Environment:** `Python`
   - **Root Directory:** `backend`
   - **Build Command:**
     ```bash
     pip install --upgrade pip && pip install -r requirements.txt
     ```
   - **Start Command:**
     ```bash
     uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2
     ```
   - **Health Check Path:** `/api/v1/health`

### 3.2 Environment Variables (Render)
Add the following environment variables in the Render Dashboard:

| Variable | Description | Example / Production Value |
| :--- | :--- | :--- |
| `ENVIRONMENT` | Runtime environment | `production` |
| `PORT` | Auto-provided by Render | `8000` |
| `HOST` | Bind address | `0.0.0.0` |
| `CORS_ORIGINS` | Permitted frontend origins | `https://campusmindbmsit.vercel.app,https://campusmind.vercel.app,http://localhost:3000` |
| `JWT_SECRET` | Cryptographic secret for access tokens | *(Generate a 64-char random hex key)* |
| `ALGORITHM` | Token signature algorithm | `HS256` |
| `DATABASE_URL` | Supabase PostgreSQL pooled connection URI | `postgresql://postgres:[PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres` |
| `SUPABASE_URL` | Supabase project URL | `https://[PROJECT-REF].supabase.co` |
| `SUPABASE_ANON_KEY` | Supabase client anon key | `eyJhbGci...` |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase elevated key (for storage & sync) | `eyJhbGci...` |
| `STORAGE_BUCKET_NAME` | Storage bucket for documents | `college-documents` |
| `GEMINI_API_KEY` | Google AI Studio API key | `AIzaSy...` |
| `AI_PROVIDER` | LLM inference provider | `gemini` |
| `LLM_MODEL` | Production reasoning model | `gemini-1.5-pro` |
| `EMBEDDING_MODEL` | Embedding model | `models/embedding-001` |
| `RERANKER_PROVIDER` | Cross-encoder reranker mode | `local` |

---

## 4. Tier 3: Frontend Deployment (Vercel)

### 4.1 Vercel Project Setup
1. Log in to [Vercel](https://vercel.com) and click **Add New...** -> **Project**.
2. Import repository `mohammedrehan143/Campusmins-ai`.
3. Set **Root Directory** to `frontend`.
4. Framework Preset: **Next.js** (auto-detected).
5. Build Command: `next build` (default).
6. Output Directory: `.next` (default).

### 4.2 Environment Variables (Vercel)
Add the following in **Settings** -> **Environment Variables**:

| Variable | Description | Value |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_API_URL` | FastAPI backend URL | `https://campusmins-ai.onrender.com/api/v1` |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase Project URL | `https://[PROJECT-REF].supabase.co` |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase Legacy/Publishable Key | `eyJhbGci...` |

Click **Deploy**. Vercel will build and serve all 8 statically optimized pages across global edge regions.

---

## 5. Post-Deployment Smoke Test Checklist

Once all tiers are deployed, perform this 5-minute smoke test:

1. **Backend Health Check:**
   ```bash
   curl -s https://campusmins-ai.onrender.com/api/v1/health
   # Expected response: {"status":"healthy","version":"1.0.0",...}
   ```
2. **Frontend Availability:**
   - Visit `https://[YOUR-VERCEL-APP].vercel.app`
   - Verify landing page renders with active metrics and navigation.
3. **Authentication Verification:**
   - Navigate to `/auth`.
   - Click **Instant Demo Sign-In -> Demo Student**.
   - Verify header shows "Role: Student" and "Sign Out" button appears.
4. **Agentic RAG Query:**
   - Navigate to `/chat`.
   - Submit: `"What is the minimum attendance requirement for semester exams?"`
   - Verify:
     - Response status is `grounded`.
     - Reasoning chain shows all 7 agent steps.
     - Document citation drawer displays source document and exact page number.
5. **Policy Conflict Inspection:**
   - Navigate to `/policies`.
   - Verify identified policy divergences between older handbooks and current 2026 regulations render with comparison tables.
6. **Evaluation Dashboard:**
   - Navigate to `/evaluation`.
   - Verify 100-question benchmark metrics (94.0% accuracy vs 47.0% vector baseline) display with interactive domain charts.

---

## 6. Troubleshooting & Operational Runbook

| Symptom | Probable Cause | Corrective Action |
| :--- | :--- | :--- |
| **401 Unauthorized in Chat** | Token missing or expired in browser session. | Click **Sign In** -> **Demo Student** in navbar or visit `/auth` to refresh the session token. |
| **Database connection refused** | Database password special characters or incorrect port. | Ensure password characters are URL-encoded in `DATABASE_URL`. Ensure port is `5432` or pooled `6543`. |
| **Table 'departments' not found** | PostgreSQL search path default is not pointing to `campusmind`. | Ensure `session.py` has `options: -csearch_path=campusmind,public` in `connect_args`. |
| **Document upload 400 Bad Request** | Unsupported extension or file > 50 MB. | Only upload `.pdf`, `.docx`, `.xlsx`, `.csv`, `.txt`, `.md` under 50 MB. |
| **Rate limit 429 Too Many Requests** | Exceeded 30 requests/minute on chat or upload. | Wait 60 seconds for the sliding rate limiter window to reset. |
