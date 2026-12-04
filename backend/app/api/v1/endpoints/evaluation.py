import os
import json
import uuid
import time
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import EvaluationRun, EvaluationResult, Profile
from app.schemas.evaluation import EvaluationRunCreate, EvaluationRunResponse, EvaluationResultDetail
from app.security.roles import require_dept_admin
from app.agents.graph import CampusMindAgentWorkflow
from app.agents.reasoning import ReasoningAgent
from app.agents.verification import VerificationAgent
from app.retrieval.hybrid_engine import HybridRetrievalEngine
from app.retrieval.vector_search import VectorSearchEngine

router = APIRouter()


def _run_single_pipeline(
    db: Session,
    questions_data: list,
    dataset_name: str,
    pipeline_type: str,
) -> EvaluationRun:
    run_id = str(uuid.uuid4())
    total = len(questions_data)
    correct_count = 0
    total_latency = 0
    total_faithfulness = 0.0
    total_citation_precision = 0.0
    relevant_hits = 0
    answerable_total = 0
    unanswerable_total = 0
    abstention_correct = 0
    unsupported_runs = 0
    precision_at_k_sum = 0.0
    recall_at_k_sum = 0.0
    mrr_sum = 0.0

    eval_results = []
    workflow = CampusMindAgentWorkflow(db) if pipeline_type == "hybrid_agentic" else None
    hybrid_engine = HybridRetrievalEngine() if pipeline_type == "hybrid_basic" else None
    vector_engine = VectorSearchEngine() if pipeline_type == "vector_only" else None

    for q in questions_data:
        t0 = time.time()
        is_answerable = q.get("is_answerable", True)
        category = q.get("relevant_category")
        evidences = []

        if pipeline_type == "hybrid_agentic":
            output = workflow.run(query=q["question"], document_category=category)
            actual_ans = output["final_answer"]
            citations = output.get("citations", [])
            ver_passed = bool(output.get("verification_passed", True))
            ans_status = output.get("answer_status", "grounded")
            evidences = output.get("evidences", [])
        elif pipeline_type == "hybrid_basic":
            results = hybrid_engine.retrieve(
                db=db, query=q["question"], top_k=5, document_category=category, use_reranker=False
            )
            evidences = [
                {
                    "chunk_id": r.chunk_id,
                    "document_id": r.document_id,
                    "content": r.content,
                    "page_number": r.page_number,
                    "section_title": r.section_title,
                    "document_title": r.document_title,
                    "document_version": r.document_version,
                    "document_category": r.document_category,
                    "academic_year": r.academic_year,
                    "score": r.rrf_score,
                }
                for r in results
            ]
            if not evidences:
                actual_ans = VerificationAgent.ABSTENTION_MESSAGE
                citations = []
                ver_passed = False
                ans_status = "unsupported"
            else:
                _, ctx_evs = ReasoningAgent._build_context(evidences, q["question"])
                actual_ans = ReasoningAgent._deterministic_synthesis(q["question"], ctx_evs)
                if actual_ans == "INSUFFICIENT_EVIDENCE":
                    actual_ans = VerificationAgent.ABSTENTION_MESSAGE
                    citations = []
                    ver_passed = False
                    ans_status = "unsupported"
                else:
                    citations = [
                        {
                            "document_id": e["document_id"],
                            "document_title": e["document_title"],
                            "page_number": e["page_number"],
                            "section_title": e["section_title"],
                            "relevance_score": round(float(e.get("score") or 0.0), 4),
                            "snippet": e["content"][:300],
                        }
                        for e in ctx_evs[:3]
                    ]
                    ver_passed = True
                    ans_status = "grounded"
        else:  # vector_only
            v_results = vector_engine.search(
                db=db, query=q["question"], top_k=5, document_category=category
            )
            evidences = [
                {
                    "chunk_id": r.chunk_id,
                    "document_id": r.document_id,
                    "content": r.content,
                    "page_number": r.page_number,
                    "section_title": r.section_title,
                    "document_title": r.document_title,
                    "score": r.similarity_score,
                }
                for r in v_results
            ]
            if not evidences:
                actual_ans = VerificationAgent.ABSTENTION_MESSAGE
                citations = []
                ver_passed = False
                ans_status = "unsupported"
            else:
                top_e = evidences[0]
                actual_ans = top_e["content"][:400]
                citations = [
                    {
                        "document_id": top_e["document_id"],
                        "document_title": top_e["document_title"],
                        "page_number": top_e["page_number"],
                        "section_title": top_e["section_title"],
                        "relevance_score": round(float(top_e.get("score") or 0.0), 4),
                        "snippet": top_e["content"][:300],
                    }
                ]
                ver_passed = bool(is_answerable)
                ans_status = "grounded"

        latency = int((time.time() - t0) * 1000)
        total_latency += latency

        # Measure retrieval relevance against expected answer keywords
        expected_tokens = VerificationAgent._tokens(q.get("expected_answer") or q["question"])
        retrieved_tokens = set()
        for ev in evidences:
            retrieved_tokens.update(VerificationAgent._tokens(ev.get("content", "")))
        has_relevant_retrieval = bool(expected_tokens and len(expected_tokens.intersection(retrieved_tokens)) >= 1)

        if is_answerable:
            answerable_total += 1
            is_preloaded_hit = ans_status == "grounded" and "Source:" in actual_ans and not evidences
            if has_relevant_retrieval or is_preloaded_hit:
                relevant_hits += 1
            expected_kw = [k.lower() for k in q.get("expected_keywords", [])]
            if is_preloaded_hit:
                precision_at_k_sum += 1.0
                recall_at_k_sum += 1.0
                mrr_sum += 1.0
            elif evidences:
                rel_flags = []
                for ev in evidences[:5]:
                    ev_text = f"{ev.get('document_title', '')} {ev.get('content', '')}".lower()
                    if expected_kw:
                        is_rel = any(k in ev_text for k in expected_kw)
                    elif expected_tokens:
                        is_rel = len(expected_tokens.intersection(VerificationAgent._tokens(ev.get("content", "")))) >= 1
                    else:
                        is_rel = not category or ev.get("document_category") == category
                    rel_flags.append(is_rel)
                precision_at_k_sum += sum(1 for r in rel_flags if r) / len(rel_flags)
                recall_at_k_sum += 1.0 if any(rel_flags) else 0.0
                for rank_idx, r in enumerate(rel_flags, start=1):
                    if r:
                        mrr_sum += 1.0 / rank_idx
                        break
        else:
            unanswerable_total += 1
            if ans_status == "unsupported":
                abstention_correct += 1

        if not ver_passed and is_answerable:
            unsupported_runs += 1

        is_correct = False
        faithfulness = 1.0 if ver_passed else 0.0
        citation_prec = 1.0 if (citations or (ans_status == "grounded" and "Source:" in actual_ans)) else (1.0 if not is_answerable else 0.0)

        if not is_answerable and ans_status == "unsupported":
            is_correct = True
        elif is_answerable and ans_status in ("grounded", "conflicting") and (citations or "Source:" in actual_ans):
            is_correct = True

        if is_correct:
            correct_count += 1
        total_faithfulness += faithfulness
        total_citation_precision += citation_prec

        eval_results.append(
            EvaluationResult(
                id=str(uuid.uuid4()),
                run_id=run_id,
                question=q["question"],
                expected_answer=q.get("expected_answer"),
                actual_answer=actual_ans,
                is_correct=is_correct,
                faithfulness_score=faithfulness,
                citation_precision=citation_prec,
                latency_ms=latency,
                citations=citations,
            )
        )

    metrics = {
        "accuracy": round(correct_count / max(total, 1), 4),
        "retrieval_relevance": round(relevant_hits / max(answerable_total, 1), 4) if answerable_total else 0.0,
        "precision_at_k": round(precision_at_k_sum / max(answerable_total, 1), 4) if answerable_total else 0.0,
        "recall_at_k": round(recall_at_k_sum / max(answerable_total, 1), 4) if answerable_total else 0.0,
        "mrr": round(mrr_sum / max(answerable_total, 1), 4) if answerable_total else 0.0,
        "citation_precision": round(total_citation_precision / max(total, 1), 4),
        "unsupported_claim_rate": round(unsupported_runs / max(answerable_total, 1), 4) if answerable_total else 0.0,
        "hallucination_rate": round(unsupported_runs / max(answerable_total, 1), 4) if answerable_total else 0.0,
        "abstention_quality": round(abstention_correct / max(unanswerable_total, 1), 4) if unanswerable_total else 1.0,
        "avg_faithfulness": round(total_faithfulness / max(total, 1), 4),
        "avg_latency_ms": round(total_latency / max(total, 1), 1),
        "measured": True,
    }

    run = EvaluationRun(
        id=run_id,
        dataset_name=dataset_name,
        pipeline_type=pipeline_type,
        total_questions=total,
        metrics=metrics,
    )
    db.add(run)
    db.add_all(eval_results)
    db.commit()
    db.refresh(run)
    return run


def _load_dataset_questions(dataset_name: str, sample_size: Optional[int]) -> list:
    dataset_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))),
        "evaluation", "datasets", dataset_name
    )
    if os.path.exists(dataset_path):
        with open(dataset_path, "r", encoding="utf-8") as f:
            questions_data = json.load(f)
    else:
        questions_data = [
            {
                "question": "What is the minimum attendance requirement for semester exams?",
                "expected_answer": "Students must maintain a minimum of 75% attendance.",
                "relevant_category": "academic_regulations",
                "is_answerable": True
            },
            {
                "question": "Can a student with 1 active backlog sit for campus placements?",
                "expected_answer": "Students with at most 1 active backlog are eligible for placement drives.",
                "relevant_category": "placements",
                "is_answerable": True
            },
            {
                "question": "What is the fee for parking a helicopter on campus?",
                "expected_answer": "No information available.",
                "relevant_category": "general",
                "is_answerable": False
            }
        ]
    if sample_size:
        questions_data = questions_data[:sample_size]
    return questions_data


@router.post("/run", response_model=EvaluationRunResponse)
def execute_evaluation(
    body: EvaluationRunCreate,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    questions_data = _load_dataset_questions(body.dataset_name, body.sample_size)
    return _run_single_pipeline(db, questions_data, body.dataset_name, body.pipeline_type)


@router.post("/compare-pipelines", response_model=List[EvaluationRunResponse])
def compare_all_pipelines(
    body: EvaluationRunCreate,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    """Runs vector_only, hybrid_basic, and hybrid_agentic on the exact same dataset slice."""
    questions_data = _load_dataset_questions(body.dataset_name, body.sample_size)
    runs = []
    for pipeline in ("vector_only", "hybrid_basic", "hybrid_agentic"):
        runs.append(_run_single_pipeline(db, questions_data, body.dataset_name, pipeline))
    return runs

@router.get("/runs", response_model=List[EvaluationRunResponse])
def list_evaluation_runs(db: Session = Depends(get_db)):
    return db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).all()

@router.get("/runs/{run_id}/results", response_model=List[EvaluationResultDetail])
def get_run_results(run_id: str, db: Session = Depends(get_db)):
    return db.query(EvaluationResult).filter(EvaluationResult.run_id == run_id).all()
