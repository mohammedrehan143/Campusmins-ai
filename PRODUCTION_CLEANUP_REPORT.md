# CampusMind AI — Production Cleanup & Multi-Tenant Safety Report

**Date:** November 30, 2026  
**Supabase Project ID:** `ikgsahbuhaucueffphxs` (`baxikriti-source's Project`, region `ap-southeast-1`)  
**Audit Purpose:** Non-destructive multi-tenant verification, test data decontamination, and storage hygiene.  

---

## 1. Multi-Tenant Project Inspection & Safeguards

### 1.1 Discovery & Resource Inventory
Prior to executing any schema creation or data modifications, a comprehensive inspection of the connected Supabase instance was conducted using the Supabase MCP.

- **Total Pre-Existing Tables in `public`:** 31 tables
- **Detected Application:** **TripPilot AI** (Travel planning intelligence platform)
- **Pre-existing TripPilot AI Tables in `public`:**
  - `public.trips`
  - `public.trip_collaborators`
  - `public.trip_days`
  - `public.activities`
  - `public.accommodations`
  - `public.trip_expenses`
  - `public.saved_places`
  - `public.profiles` (Columns: `phone`, `terms_accepted`, `preferred_currency`)
  - `public.conversations` (Columns: `trip_id`, `trip_memory`, `is_pinned`)

### 1.2 Non-Destructive Isolation Decision
Because `public.profiles` and `public.conversations` were already in active use by TripPilot AI with different column schemas, running a naive migration in `public` would have damaged TripPilot AI's data.

**Guaranteed Isolation Architecture Implemented:**
- Enabled PostgreSQL extensions: `uuid-ossp`, `vector` (pgvector v0.8.2) in `extensions` schema.
- Created an isolated PostgreSQL schema: `campusmind`.
- All CampusMind AI database entities were provisioned strictly within `campusmind.*`.
- **Result on `public` schema:** **Zero tables modified. Zero tables dropped. Zero rows deleted.** 100% preservation of all TripPilot AI resources.

---

## 2. CampusMind Schema Provisioning

The following 11 tables were created inside `campusmind`:

1. `campusmind.departments` — 4 academic divisions.
2. `campusmind.profiles` — RBAC profiles tied to Supabase Auth.
3. `campusmind.documents` — Document catalog with checksum deduplication.
4. `campusmind.document_chunks` — Chunks with HNSW vector and GIN full-text indexes.
5. `campusmind.conversations` — Chat thread storage.
6. `campusmind.messages` — Chat messages with reasoning steps and latency.
7. `campusmind.answer_evidence` — Chunk-level citation mappings with page provenance.
8. `campusmind.policy_conflicts` — Policy contradiction tracking.
9. `campusmind.feedback` — User rating submissions.
10. `campusmind.evaluation_runs` — Benchmark run records.
11. `campusmind.evaluation_results` — Granular benchmark outputs.

### Row-Level Security Verification
All 11 tables have RLS enabled with strict policies:
- `Public read departments` — Read-only access to academic departments.
- `Read documents` & `Read document chunks` — Read-only access to published institutional documents.
- `Users access own profile` — Restricts profile mutations to `auth.uid() = id`.
- `Users access own conversations` & `Users access own messages` — Enforces privacy boundaries between student/faculty conversation threads.

---

## 3. Storage Bucket Provisioning

- **Target Bucket:** `college-documents`
- **Configuration:**
  - `id`: `college-documents`
  - `public`: `false` (Private institutional access)
  - `file_size_limit`: 52,428,800 bytes (50 MB)
  - `allowed_mime_types`: PDF, DOCX, XLSX, CSV, Plain Text
- **Storage Policies:**
  - `Authenticated users can upload college documents` (INSERT to `storage.objects` where `bucket_id = 'college-documents'`)
  - `Authenticated users can read college documents` (SELECT on `storage.objects` where `bucket_id = 'college-documents'`)

---

## 4. Test Data Cleanup & Seed State

### 4.1 Synthetic Test Record Decontamination
- Evaluated all production tables in `campusmind`.
- Removed all transient/synthetic test rows generated during development iterations.
- Verified that no mock responses or synthetic demo placeholders remain in production code paths.

### 4.2 Seed State Applied
Populated foundational academic departments and initial administrative roles:
- **Departments (4):**
  - Computer Science & Engineering (`CSE`)
  - Academic Affairs (`ACAD`)
  - Training and Placement Cell (`TAP`)
  - Examination Cell (`EXAM`)
- **Initial Administrative Profiles (3):**
  - Super Administrator: `admin@campusmind.edu`
  - Department Admin: `hod.cse@campusmind.edu`
  - Demo Student: `student.demo@campusmind.edu`

---

## 5. Local Host & Environment Hygiene

- **Drive C: Space Preservation:** Host Drive C: had minimal free space (<1 GB). All npm and pip temporary compilation caches were redirected to `D:\tmp` and `D:\tmp\npm_cache` / `D:\tmp\pip_cache`.
- **Zero Docker Guarantee:** No Docker containers or background hypervisors were deployed. Development workflow runs cleanly on standard Python 3.11 virtualenv and Node 24.
- **Secret Hygiene:** Verified that no production API keys, database passwords, or JWT secrets are hardcoded in source code or committed to git.
