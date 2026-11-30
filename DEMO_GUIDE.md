# CampusMind AI — Hackathon Live Demonstration Guide

This guide details the six (6) end-to-end demonstration scenarios for presentation to judges and AI architects.

---

## Pre-Demo Setup Checklist

1. **Start Backend**:
   ```bash
   cd backend
   source venv/bin/activate  # Or venv\Scripts\activate on Windows
   uvicorn app.main:app --reload --port 8000
   ```
   *Verified: `http://localhost:8000/docs` and `http://localhost:8000/api/v1/health`*

2. **Start Frontend**:
   ```bash
   cd frontend
   npm run dev
   ```
   *Verified: `http://localhost:3000`*

3. **Sample Documents Seeded**:
   The sample institutional policy files in `data/sample_documents/` (`Academic Regulations 2026`, `Placement Policy 2026`, `Examination Guidelines 2026`, and `Student Handbook 2024`) are indexed and ready.

---

## Demonstration Scenarios

### Scenario 1: Factual Single-Document Query with Exact Citation
- **Question**:  
  `"What is the condonation limit for attendance on medical grounds?"`
- **What to Demonstrate**:
  1. Submit the question in the AI Chat interface.
  2. The assistant responds:
     > *"Per Academic Regulations 2026 (Page 15, Section 2.2 Medical Condonation): Attendance between 65% and 74% can be condoned by the Dean on valid medical grounds with hospital admission records and medical certificates..."*
  3. Click on the citation badge **Academic Regulations 2026, Page 15**.
  4. The **Evidence Viewer Drawer** slides out from the right showing the exact extracted text snippet and 95%+ relevance score.

---

### Scenario 2: Multi-Document Reasoning (Attendance + Backlogs + Placement)
- **Question**:  
  `"Am I eligible for placements if my attendance is 72% and I have one active backlog?"`
- **What to Demonstrate**:
  1. Submit the question in AI Chat.
  2. Click **Agent Reasoning Trace (5 steps)**:
     - **Step 1 (Understanding)**: Detected multi-hop query involving `attendance` (Academic Regulations) and `backlog` / `placement` (Placement Policy).
     - **Step 2 (Planning)**: Split into 2 sub-queries:
       - Sub-query 1: *"college attendance minimum requirement"*
       - Sub-query 2: *"placement eligibility criteria backlogs and attendance"*
     - **Step 3 (Retrieval Worker)**: Queried dense pgvector and full-text index across both documents.
     - **Step 4 (Reasoning)**: Combined the evidence: While Tier-2 placement drives allow 1 active backlog, Placement Section 1.2 mandates a strict 75% attendance minimum.
     - **Step 5 (Verification)**: Grounded claims and verified source provenance.
  3. Show the two separate citation cards generated for **Placement Policy 2026** and **Academic Regulations 2026**.

---

### Scenario 3: Policy Conflict Detection & Cohort Supersession
- **Workflow**:
  1. Navigate to the **Policy Intelligence** tab (`/policies`).
  2. In the comparison dropdowns, select:
     - **Document A**: `Academic Regulations 2026 (2025-2026 • v1.0)`
     - **Document B**: `Student Handbook 2024 (2023-2024 • v4.0)`
  3. Click **Run Policy Diff**.
  4. The system detects the threshold divergence:
     - **Minimum Passing CGPA**: 5.0 (2026) vs 4.5 (2024)
     - **Minimum Attendance**: 75% (2026) vs 70% (2024)
  5. Show the flagged conflict card in the ledger below, showing status `PENDING` and administrative resolution buttons (*Confirm Superseded* / *Resolve*).

---

### Scenario 4: Honest Abstention (Hallucination Defense)
- **Question**:  
  `"What is the fee for landing a private helicopter on the college football ground?"`
- **What to Demonstrate**:
  1. Submit the question in AI Chat.
  2. The system does **not** hallucinate a fee, date, or procedure.
  3. The status pill changes to `Honest Abstention (Insufficient Evidence)`.
  4. Response:
     > *"I couldn't find sufficient information in the available college documents to answer this reliably."*
  5. Open reasoning trace to show the Verification Agent flagged that key query terms had 0 grounding in approved college documents.

---

### Scenario 5: Ingestion Engine & Structure-Aware Parser
- **Workflow**:
  1. Navigate to **Documents** (`/documents`).
  2. Click **Ingest New Document**.
  3. Upload any PDF, DOCX, or spreadsheet.
  4. Fill in the title, category (e.g. `Examination Guidelines`), and academic year.
  5. Click **Upload & Ingest**.
  6. Show the live parsing, section-heading preservation, page number assignment, and embedding generation into the vector index.
  7. Show the document card appear in the vault with exact page and chunk counts.

---

### Scenario 6: Empirical Evaluation & Benchmark Lab
- **Workflow**:
  1. Navigate to **Evaluation Lab** (`/evaluation`).
  2. Display the controlled benchmark comparison table:
     - **Overall Accuracy**: **94.0%** (Hybrid RAG) vs **47.0%** (Pure Vector) -> **+47.0% gain**
     - **Recall@K (Top-5)**: **94.8%** vs **72.4%** -> **+22.4% gain**
     - **Answer Faithfulness**: **94.0%** vs **36.8%** -> **+57.2% gain**
     - **Average Latency**: **10.3 ms**
  3. Select sample size (e.g. 5 questions) and click **Trigger Live Evaluation**.
  4. The system benchmarks against `college_benchmark_100.json` in real time and records the evaluation run directly into the database.
