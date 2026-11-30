# CampusMind AI — Testing & Verification Strategy

## 1. Overview

Testing ensures every component—from text extraction and OCR to hybrid retrieval, reranking, LangGraph agent workflows, and API authentication—works reliably and predictably.

```
       ┌────────────────────────┐
       │   End-to-End Tests     │  (Playwright / Complete API Workflows)
       ├────────────────────────┤
       │   Integration Tests    │  (PostgreSQL/pgvector, RRF, Hybrid Search)
       ├────────────────────────┤
       │      Unit Tests        │  (Chunking, Parsers, Agents, Citation Checks)
       └────────────────────────┘
```

---

## 2. Running Backend Tests

Backend tests use `pytest` and `pytest-asyncio`.

```bash
cd backend

# Run all unit and integration tests
pytest -v

# Run with coverage report
pytest --cov=app tests/

# Run specific test modules
pytest tests/test_ingestion.py -v
pytest tests/test_retrieval.py -v
pytest tests/test_agents.py -v
```

---

## 3. Test Coverage Areas

1. **Document Ingestion**:
   - `test_pdf_extraction`: Validates PyMuPDF extraction, page numbering, section detection.
   - `test_docx_xlsx_parsers`: Validates tabular extraction and text preservation.
   - `test_chunking_strategy`: Checks structural boundary preservation, chunk overlaps, and metadata attachment.
   - `test_duplicate_detection`: Validates SHA-256 checksum duplicate prevention.

2. **Retrieval & Reranking**:
   - `test_semantic_vector_search`: Validates pgvector cosine similarity retrieval.
   - `test_full_text_search`: Validates PostgreSQL tsvector keyword match for college terminology.
   - `test_reciprocal_rank_fusion`: Tests rank-combination math on simulated result sets.
   - `test_reranker`: Tests cross-encoder scoring and score thresholding.

3. **Agentic Workflows (LangGraph)**:
   - `test_query_understanding`: Verifies intent classification and subquestion breakdown.
   - `test_multi_hop_reasoning`: Verifies multi-document synthesis (e.g., Attendance + Placement backlogs).
   - `test_verification_and_abstention`: Ensures unanswerable queries abstain without hallucinating.
   - `test_policy_conflict_detection`: Ensures conflicting clauses across document versions are flagged.

4. **API & Security**:
   - `test_auth_guard`: Checks 401 Unauthorized for missing/invalid bearer tokens.
   - `test_rbac_permissions`: Validates student vs. admin access limits.
   - `test_document_upload_api`: Validates MIME-type filtering and error responses.

---

## 4. Benchmark Evaluation Framework

To evaluate RAG quality, we run automated benchmarks across 100 verified college query pairs:
- **Retrieval Metrics**: Recall@K, Mean Reciprocal Rank (MRR), nDCG@K.
- **Answer Quality**: Faithfulness (evidence alignment), Citation Precision, Citation Completeness.
- **Safety**: Abstention Accuracy on unanswerable test queries.
- **Baseline Comparison**: Pure vector search vs. Advanced Hybrid RAG (pgvector + FTS + Reranking).

Command to run evaluation benchmark:
```bash
python -m evaluation.scripts.run_eval --dataset evaluation/datasets/college_benchmark_100.json
```
