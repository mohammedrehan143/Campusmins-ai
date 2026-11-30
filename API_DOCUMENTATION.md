# CampusMind AI — REST API Documentation

Base URL: `http://localhost:8000/api/v1`

All protected endpoints require an `Authorization: Bearer <token>` header issued by Supabase Auth.

---

## 1. System & Health

### `GET /health`
Returns service status, database connectivity, and version information.
- **Response**: `200 OK`
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "database": "connected",
  "ai_provider": "gemini"
}
```

---

## 2. Authentication & User Profiles

### `GET /api/v1/users/me`
Fetches current authenticated user's profile and assigned role.
- **Headers**: `Authorization: Bearer <JWT>`
- **Response**: `200 OK`
```json
{
  "id": "usr_uuid",
  "email": "student@college.edu",
  "full_name": "Rehan Mohammed",
  "role": "student",
  "department_id": "dept_uuid"
}
```

### `PATCH /api/v1/users/me`
Updates profile details (full name, department).

---

## 3. Documents & Ingestion

### `POST /api/v1/documents/upload`
Uploads an institutional document for processing and indexing.
- **Form-data**:
  - `file`: Binary document file (PDF, DOCX, XLSX, CSV, image)
  - `title`: Document Title
  - `department_id`: Department UUID
  - `document_category`: "academic_regulations" | "examination" | "placements" | "circulars"
  - `academic_year`: e.g., "2025-2026"
  - `version`: e.g., "v1.2"
  - `effective_date`: "YYYY-MM-DD"
- **Response**: `202 Accepted`
```json
{
  "document_id": "doc_uuid",
  "title": "Academic Regulations 2026",
  "status": "uploaded",
  "checksum": "sha256_hash",
  "message": "Document queued for ingestion"
}
```

### `GET /api/v1/documents`
Lists documents with optional filtering by department, category, academic year, and status.

### `GET /api/v1/documents/{document_id}`
Retrieves document details, chunk count, and processing status.

### `GET /api/v1/documents/{document_id}/status`
Polls ingestion progress: `uploaded` -> `processing` -> `indexed` | `failed`.

### `DELETE /api/v1/documents/{document_id}`
Archives or permanently removes a document and its associated vector chunks (Admin only).

---

## 4. Hybrid Retrieval & Chat

### `POST /api/v1/chat`
Conversational endpoint orchestrating LangGraph reasoning and retrieval.
- **Request Body**:
```json
{
  "conversation_id": "optional_conv_uuid",
  "message": "Am I eligible for campus placements if my attendance is 72% and I have 1 backlog?",
  "department_id": "optional_dept_filter",
  "academic_year": "2025-2026"
}
```
- **Response**: `200 OK`
```json
{
  "conversation_id": "conv_uuid",
  "message_id": "msg_uuid",
  "answer": "According to the Placement Regulations 2026 (Page 12), students must maintain a minimum of 75% attendance to be eligible for on-campus drives...",
  "answer_status": "grounded",
  "citations": [
    {
      "document_id": "doc_uuid",
      "document_title": "Placement Policy 2026",
      "page_number": 12,
      "section_title": "Section 4.1 Attendance Criteria",
      "relevance_score": 0.89,
      "snippet": "Candidates must have an aggregate attendance of at least 75%..."
    }
  ],
  "reasoning_steps": [
    "Identified multi-hop query: Attendance Policy + Placement Backlog Rules",
    "Retrieved 4 chunks from 2 distinct documents",
    "Verified claims against evidence"
  ]
}
```

### `POST /api/v1/search`
Direct hybrid retrieval (vector + keyword + reranker) without generation.

---

## 5. Policy Intelligence & Conflicts

### `POST /api/v1/policies/compare`
Compares two documents or versions to identify divergent clauses or supersessions.

### `GET /api/v1/policies/conflicts`
Lists detected policy contradictions flagged for review.

### `PATCH /api/v1/policies/conflicts/{conflict_id}`
Updates review status (`resolved`, `dismissed`, `superseded`).

---

## 6. Feedback & Administration

### `POST /api/v1/feedback`
Submits user feedback (`rating`: 1-5, `comment`) on a specific response.

### `GET /api/v1/admin/analytics`
System analytics: total documents, query volume, latency distribution, feedback score.

### `POST /api/v1/evaluation/run`
Triggers benchmark evaluation against the test questions dataset.
