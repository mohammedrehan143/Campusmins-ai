"""Run the labelled 30-question RAG evaluation against the configured database."""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "backend")))

from app.agents.graph import CampusMindAgentWorkflow
from app.core.config import settings
from app.database.models import Base, Document
from app.database.session import SessionLocal
from app.ingestion.service import IngestionService


def _build_session_factory(database_url: Optional[str]):
    if not database_url:
        return SessionLocal
    engine_options = {"connect_args": {"check_same_thread": False}} if database_url.startswith("sqlite") else {}
    if database_url in ("sqlite://", "sqlite:///:memory:"):
        engine_options["poolclass"] = StaticPool
    engine = create_engine(database_url, **engine_options)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _seed_sample_documents(db) -> None:
    sample_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "sample_documents"))
    documents = [
        ("Academic_Regulations_2026.txt", "Academic Regulations 2026", "academic_regulations", "2025-2026", "1.0"),
        ("Placement_Policy_2026.txt", "Placement Policy 2026", "placements", "2025-2026", "2.1"),
        ("Examination_Guidelines_2026.txt", "Examination Guidelines 2026", "examination", "2025-2026", "1.0"),
        ("Student_Handbook_2024.txt", "Student Handbook 2024", "general", "2023-2024", "4.0"),
    ]
    for filename, title, category, year, version in documents:
        path = os.path.join(sample_dir, filename)
        if not os.path.exists(path) or db.query(Document).filter(Document.filename == filename).first():
            continue
        document = Document(
            title=title,
            filename=filename,
            file_type="txt",
            storage_path=path,
            document_category=category,
            academic_year=year,
            version=version,
            status="active",
            processing_status="uploaded",
            checksum=IngestionService.calculate_checksum(path),
            file_size_bytes=os.path.getsize(path),
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        IngestionService.process_document(db, document.id)


def _contains_fact(answer: str, fact: str) -> bool:
    normalized_answer = " ".join(answer.casefold().split())
    normalized_fact = " ".join(fact.casefold().split())
    return normalized_fact in normalized_answer


def _document_match(title: str, expected: str) -> bool:
    return title.strip().casefold() == expected.strip().casefold()


def run_evaluation(
    dataset_path: str,
    output_path: Optional[str] = None,
    retrieval_k: int = 5,
    database_url: Optional[str] = None,
    seed_samples: bool = False,
    offline: bool = False,
) -> Dict:
    with open(dataset_path, "r", encoding="utf-8") as dataset_file:
        payload = json.load(dataset_file)
    cases = payload["questions"] if isinstance(payload, dict) else payload
    if not cases:
        raise ValueError("The evaluation dataset contains no questions.")

    if offline:
        # Allows a reproducible local run without provider calls or key exposure.
        settings.ENVIRONMENT = "test"
        settings.GEMINI_API_KEY = ""
        settings.GROQ_API_KEY = ""
    session_factory = _build_session_factory(database_url)
    db = session_factory()
    rows = []
    try:
        if seed_samples:
            _seed_sample_documents(db)
        workflow = CampusMindAgentWorkflow(db)
        for index, case in enumerate(cases, start=1):
            started = time.perf_counter()
            result = workflow.run(case["question"])
            latency_ms = round((time.perf_counter() - started) * 1000, 1)

            expected_docs = case.get("expected_documents", [])
            evidence = result.get("evidences", [])
            ranked_titles = [item.get("document_title", "") for item in evidence]
            expected_doc_ranks = [
                next((rank for rank, title in enumerate(ranked_titles, start=1) if _document_match(title, expected)), None)
                for expected in expected_docs
            ]
            hits = [rank for rank in expected_doc_ranks if rank is not None]
            recall_at_k = (
                sum(1 for rank in expected_doc_ranks if rank is not None and rank <= retrieval_k) / len(expected_doc_ranks)
                if expected_doc_ranks else None
            )
            reciprocal_rank = 1 / min(hits) if hits else 0.0
            relevant_chunk_found = bool(hits)

            answer = result.get("final_answer", "")
            abstained = result.get("answer_status") == "unsupported"
            expected_abstention = bool(case.get("expected_abstention", False))
            if expected_abstention:
                answer_correct = abstained
            else:
                required_facts = case.get("required_facts", [])
                facts_match = all(_contains_fact(answer, fact) for fact in required_facts)
                answer_correct = not abstained and facts_match

            citations = result.get("citations", [])
            if citations:
                correct_citations = sum(
                    1 for citation in citations
                    if any(_document_match(citation.get("document_title", ""), expected) for expected in expected_docs)
                )
                citation_precision = correct_citations / len(citations)
            else:
                correct_citations = 0
                citation_precision = None
            citation_completeness = (
                len({expected for expected in expected_docs if any(
                    _document_match(citation.get("document_title", ""), expected) for citation in citations
                )}) / len(expected_docs)
                if expected_docs else None
            )

            unsupported_count = len(result.get("unsupported_claims", []))
            verified_count = int(result.get("verified_claim_count", 0))
            rows.append({
                "id": case.get("id", f"Q{index:03d}"),
                "question": case["question"],
                "answer": answer,
                "answer_status": result.get("answer_status"),
                "expected_abstention": expected_abstention,
                "abstained": abstained,
                "answer_correct": answer_correct,
                "required_facts": case.get("required_facts", []),
                "retrieved_documents": sorted(set(ranked_titles)),
                "retrieved_chunk_ids": [item.get("chunk_id") for item in evidence],
                "expected_documents": expected_docs,
                "expected_document_ranks": expected_doc_ranks,
                "recall_at_k": recall_at_k,
                "mrr": reciprocal_rank if expected_docs else None,
                "relevant_chunk_found": relevant_chunk_found if expected_docs else None,
                "citations": [
                    {"document_id": citation.get("document_id"), "document_title": citation.get("document_title"), "page": citation.get("page_number")}
                    for citation in citations
                ],
                "citation_precision": citation_precision,
                "citation_completeness": citation_completeness,
                "verified_claim_count": verified_count,
                "unsupported_claim_count": unsupported_count,
                "latency_ms": latency_ms,
            })

    finally:
        db.close()

    def mean(values: List[float]) -> Optional[float]:
        return round(sum(values) / len(values), 4) if values else None

    retrieval_rows = [row for row in rows if row["recall_at_k"] is not None]
    citation_rows = [row for row in rows if row["citation_precision"] is not None]
    total_claims = sum(row["verified_claim_count"] + row["unsupported_claim_count"] for row in rows)
    unsupported_claims = sum(row["unsupported_claim_count"] for row in rows)
    expected_abstention_correct = sum(
        1 for row in rows if row["expected_abstention"] == row["abstained"]
    )

    metrics = {
        "question_count": len(rows),
        "retrieval_k": retrieval_k,
        "retrieval_recall_at_k": mean([row["recall_at_k"] for row in retrieval_rows]),
        "mrr": mean([row["mrr"] for row in retrieval_rows]),
        "relevant_chunk_retrieval_rate": mean([float(row["relevant_chunk_found"]) for row in retrieval_rows]),
        "answer_correctness": mean([float(row["answer_correct"]) for row in rows]),
        "citation_accuracy_precision": mean([row["citation_precision"] for row in citation_rows]),
        "citation_completeness": mean([row["citation_completeness"] for row in rows if row["citation_completeness"] is not None]),
        "unsupported_claim_rate": round(unsupported_claims / total_claims, 4) if total_claims else None,
        "abstention_accuracy": round(expected_abstention_correct / len(rows), 4),
        "mean_latency_ms": mean([row["latency_ms"] for row in rows]),
    }
    report = {
        "dataset": os.path.basename(dataset_path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generation_provider": "groq",
        "generation_model": settings.GROQ_MODEL,
        "embedding_provider": "gemini",
        "embedding_model": settings.EMBEDDING_MODEL,
        "metrics": metrics,
        "results": rows,
    }

    if output_path is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        output_path = os.path.abspath(os.path.join(
            os.path.dirname(__file__), "..", "reports", f"rag_eval_{stamp}.json"
        ))
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as output_file:
        json.dump(report, output_file, ensure_ascii=False, indent=2)

    print(json.dumps({"report_path": os.path.abspath(output_path), "metrics": metrics}, ensure_ascii=False, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate hybrid retrieval and grounded answer quality.")
    parser.add_argument(
        "--dataset",
        default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "datasets", "rag_accuracy_30.json")),
        help="JSON dataset path (defaults to the 30-question RAG suite).",
    )
    parser.add_argument("--output", default=None, help="Optional JSON report path.")
    parser.add_argument("--k", type=int, default=5, help="K used for Retrieval Recall@K.")
    parser.add_argument("--database-url", default=None, help="Optional database URL; use sqlite:///:memory: for an isolated run.")
    parser.add_argument("--seed-samples", action="store_true", help="Index the checked-in sample documents before evaluation.")
    parser.add_argument("--offline", action="store_true", help="Disable external model calls and use local embedding/source-excerpt fallbacks.")
    args = parser.parse_args()
    run_evaluation(args.dataset, args.output, args.k, args.database_url, args.seed_samples, args.offline)


if __name__ == "__main__":
    main()
