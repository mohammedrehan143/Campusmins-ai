from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, START, END
from app.agents.state import AgentState
from app.agents.understanding import QueryUnderstandingAgent
from app.agents.planner import QueryPlanningAgent
from app.agents.retrieval_worker import RetrievalWorkerAgent
from app.agents.reasoning import ReasoningAgent
from app.agents.policy_checker import PolicyComparisonAgent
from app.agents.verification import VerificationAgent
from app.agents.composer import ResponseComposerAgent

class CampusMindAgentWorkflow:
    """LangGraph-orchestrated multi-agent intelligence graph."""

    def __init__(self, db: Session):
        self.db = db
        self.workflow = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(AgentState)

        # Worker instance
        retrieval_worker = RetrievalWorkerAgent(self.db)

        # Register nodes
        graph.add_node("understand", QueryUnderstandingAgent.execute)
        graph.add_node("plan", QueryPlanningAgent.execute)
        graph.add_node("retrieve", retrieval_worker.execute)
        graph.add_node("reason", ReasoningAgent.execute)
        graph.add_node("check_policy", PolicyComparisonAgent.execute)
        graph.add_node("verify", VerificationAgent.execute)
        graph.add_node("compose", ResponseComposerAgent.execute)

        # Define deterministic linear and conditional edges
        graph.add_edge(START, "understand")
        graph.add_edge("understand", "plan")
        graph.add_edge("plan", "retrieve")
        graph.add_edge("retrieve", "reason")
        graph.add_edge("reason", "check_policy")
        graph.add_edge("check_policy", "verify")
        graph.add_edge("verify", "compose")
        graph.add_edge("compose", END)

        return graph.compile()

    def run(
        self,
        query: str,
        department_id: Optional[str] = None,
        document_category: Optional[str] = None,
        academic_year: Optional[str] = None
    ) -> AgentState:
        initial_state: AgentState = {
            "query": query,
            "department_id": department_id,
            "document_category": document_category,
            "academic_year": academic_year,
            "intent": "policy_inquiry",
            "entities": [],
            "is_multi_hop": False,
            "sub_queries": [],
            "evidences": [],
            "context_evidences": [],
            "reasoning_summary": "",
            "policy_conflicts": [],
            "verification_passed": True,
            "unsupported_claims": [],
            "verified_claim_count": 0,
            "answer_status": "grounded",
            "final_answer": "",
            "citations": [],
            "reasoning_steps": []
        }

        final_state = self.workflow.invoke(initial_state)
        return final_state
