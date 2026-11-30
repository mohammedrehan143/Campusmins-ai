from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.agents.state import AgentState, RetrievedEvidence
from app.retrieval.hybrid_engine import HybridRetrievalEngine

class RetrievalWorkerAgent:
    """Agent 3: Executes hybrid retrieval across sub-queries and aggregates evidence."""

    def __init__(self, db: Session):
        self.db = db
        self.engine = HybridRetrievalEngine()

    def execute(self, state: AgentState) -> Dict[str, Any]:
        all_evidences: Dict[str, RetrievedEvidence] = {}
        sub_queries = state.get("sub_queries", [{"sub_query": state["query"], "target_category": None}])

        for sq in sub_queries:
            results = self.engine.retrieve(
                db=self.db,
                query=sq["sub_query"],
                top_k=4,
                department_id=state.get("department_id"),
                document_category=sq.get("target_category") or state.get("document_category"),
                academic_year=state.get("academic_year"),
                use_reranker=True
            )

            for r in results:
                if r.chunk_id not in all_evidences:
                    all_evidences[r.chunk_id] = {
                        "chunk_id": r.chunk_id,
                        "document_id": r.document_id,
                        "content": r.content,
                        "page_number": r.page_number,
                        "section_title": r.section_title,
                        "document_title": r.document_title,
                        "document_version": r.document_version,
                        "document_category": r.document_category,
                        "academic_year": r.academic_year,
                        "score": r.rerank_score
                    }
                else:
                    # Keep maximum score if retrieved multiple times
                    all_evidences[r.chunk_id]["score"] = max(all_evidences[r.chunk_id]["score"], r.rerank_score)

        evidence_list = sorted(all_evidences.values(), key=lambda x: x["score"], reverse=True)
        step = f"Retrieved {len(evidence_list)} evidence chunks across {len(set(e['document_id'] for e in evidence_list))} documents"

        return {
            "evidences": evidence_list,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
