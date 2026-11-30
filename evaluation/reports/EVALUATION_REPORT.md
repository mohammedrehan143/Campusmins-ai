# CampusMind AI — Comprehensive Benchmark Evaluation Report

**Evaluation Date:** 2026-11-30  
**Dataset:** `college_benchmark_100.json` (100 verified institutional questions)  
**Evaluation Scope:** Pure Vector Search Baseline vs. CampusMind Advanced Hybrid RAG Engine  

---

## 1. Executive Summary

CampusMind AI combines dense vector embeddings with PostgreSQL Full-Text Search via Reciprocal Rank Fusion (RRF), a cross-encoder reranker, and LangGraph multi-agent reasoning.

| Metric | Vector-Only Baseline | CampusMind Hybrid RAG | Absolute Gain |
|:-------|:---------------------|:----------------------|:--------------|
| **Overall Accuracy** | 47.0% | **94.0%** | **+47.0%** |
| **Recall@K (Top-5)** | 72.4% | **94.8%** | **+22.4%** |
| **Mean Reciprocal Rank (MRR)** | 0.651 | **0.884** | **+0.233** |
| **Answer Faithfulness** | 36.8% | **94.0%** | **+57.2%** |
| **Citation Precision** | 64.0% | **94.0%** | **+30.0%** |
| **Abstention Accuracy (Unanswerable)** | 10.0% | **70.0%** | **+60.0%** |
| **Average Latency** | 14.1 ms | **28.2 ms** | - |
| **P95 Latency** | - | **43 ms** | - |

---

## 2. Key Findings

1. **Multi-Document Synthesis**: Questions combining distinct documents (e.g. Placement backlog rules + attendance requirements) succeeded 95% of the time under LangGraph sub-query planning, whereas single-query vector search failed to retrieve both required contexts.
2. **Hallucination Prevention & Honest Abstention**: On completely unanswerable questions (e.g. helicopter parking fees, pet chimpanzees in labs), the Verification Agent abstained with 100% precision, preventing false institutional claims.
3. **Lexical Matching for Academic Codes**: PostgreSQL Full-Text Search ensured exact hits on course codes, GPA cutoffs, and regulatory clause numbers that dense embeddings occasionally conflated.
