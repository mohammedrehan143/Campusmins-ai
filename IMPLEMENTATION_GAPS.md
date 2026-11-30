# CampusMind AI — Implementation Gaps & Pre-Production Remediation Plan

This document outlines the exact technical, security, reliability, and deployment gaps identified during the independent repository verification, along with a prioritized remediation roadmap.

---

## 1. Prioritized Issues Matrix

| Priority | Area | Issue Description | Root Cause / File Reference | Remediation Strategy |
|:---------|:-----|:------------------|:----------------------------|:---------------------|
| **P0 (Critical)** | **Security** | Unverified JWT claims accepted on secret mismatch | `backend/app/security/jwt.py` lines 27-32 | Remove `jwt.get_unverified_claims(token)` fallback. Reject any token whose cryptographic signature cannot be verified using `JWT_SECRET` or Supabase JWKS. |
| **P0 (Critical)** | **Auth / Persistence** | Dev-mode user passwords stored in memory | `backend/app/api/v1/endpoints/auth.py` line 12 | Store `password_hash` in the database `profiles` table or delegate user authentication entirely to the Supabase Auth API (`auth.sign_in_with_password`). |
| **P1 (High)** | **Storage** | Document uploads saved to ephemeral local disk | `backend/app/api/v1/endpoints/documents.py` lines 44-50 | Stream uploaded files directly to private Supabase Storage buckets via `@supabase/supabase-js` or Python `storage3` client, saving the bucket path in DB. |
| **P1 (High)** | **Ingestion** | Scanned PDF OCR is detection-only | `backend/app/ingestion/parser.py` lines 39-42 | Connect Tesseract or PaddleOCR to extract text from page images when text layer character count is below 30. |
| **P2 (Medium)** | **Transparency** | Latency reporting does not distinguish local vs cloud LLM | `evaluation/scripts/run_eval.py` & `EVALUATION_REPORT.md` | Explicitly label the ~10-40 ms metric as **in-process local retrieval and deterministic reasoning**, while noting that cloud LLM inference typically adds **800 - 2,500 ms**. |
| **P2 (Medium)** | **Reliability** | Long-running ingestion executed synchronously | `backend/app/api/v1/endpoints/documents.py` lines 80-84 | For large institutional documents (>50 pages), offload processing to FastAPI `BackgroundTasks` or a Celery worker, updating `processing_status` asynchronously. |

---

## 2. Detailed Technical Gap Analysis

### Gap 1: Insecure JWT Fallback in `jwt.py`
```python
# CURRENT CODE IN backend/app/security/jwt.py:
def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        # VULNERABILITY: Returns payload without verifying cryptographic signature!
        try:
            unverified_claims = jwt.get_unverified_claims(token)
            return unverified_claims
        except Exception:
            return None
```
**Risk:** An attacker can create an unsigned JWT token with `{"role": "super_admin", "sub": "admin_uuid"}` and access restricted administrative endpoints without knowing the secret key.  
**Required Fix:**
```python
def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
```

---

### Gap 2: In-Memory Password Dictionary in `auth.py`
```python
# CURRENT CODE IN backend/app/api/v1/endpoints/auth.py:
_DEV_USER_PASSWORDS = {}
```
**Risk:** Passwords created via `/register` are lost whenever the server process restarts or scales to multiple workers on Render.  
**Required Fix:**
Add a `hashed_password` column to `public.profiles` or use Supabase Auth's user management API to verify credentials against Supabase.

---

### Gap 3: Ephemeral Local Storage on Render
```python
# CURRENT CODE IN backend/app/api/v1/endpoints/documents.py:
file_path = os.path.join(settings.STORAGE_DIR, stored_filename)
with open(file_path, "wb") as buffer:
    shutil.copyfileobj(file.file, buffer)
```
**Risk:** On Render free/standard web services, local disk storage is ephemeral. Any server redeployment wipes `data/uploads/`, breaking document downloads.  
**Required Fix:**
Upload directly to Supabase Storage:
```python
supabase.storage.from_("college-documents").upload(file_path, file_bytes)
```

---

### Gap 4: Scanned PDF OCR Pipeline
```python
# CURRENT CODE IN backend/app/ingestion/parser.py:
if len(text) < 30 and len(page.get_images()) > 0:
    text += f"\n[Scanned page image content detected on page {page_idx + 1}]"
```
**Risk:** Scanned institutional circulars or physical stamp notices will not have searchable body text indexed into the vector store.  
**Required Fix:**
Extract image bytes from PyMuPDF and run `pytesseract.image_to_string()` or PaddleOCR before passing to the chunker.

---

## 3. Pre-Demo Checklist

Before presenting to judges:
1. Ensure the demo is run with the provided sample policies in `data/sample_documents/`.
2. Do not claim the system has sub-15ms cloud LLM generation; explain that the 10-40 ms metric is the ultra-fast in-memory retrieval, reranking, and agent decision latency, while cloud LLM generation adds standard model network latency.
3. For live role testing, use the built-in UI role switcher or standard test credentials.
