from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, START, END
from app.agents.state import AgentState
from app.agents.understanding import QueryUnderstandingAgent
from app.agents.planner import QueryPlanningAgent
from app.agents.retrieval_worker import RetrievalWorkerAgent
from app.agents.evidence_selector import EvidenceSelectionAgent
from app.agents.reasoning import ReasoningAgent
from app.agents.policy_checker import PolicyComparisonAgent
from app.agents.verification import VerificationAgent
from app.agents.composer import ResponseComposerAgent
from app.services.knowledge_lookup import BmsitKnowledgeLookup

class CampusMindAgentWorkflow:
    """LangGraph-orchestrated multi-agent intelligence graph."""

    CONVERSATIONAL_RESPONSES = {
        "greeting": (
            "Hello! I'm CampusMind AI, your college assistant. I can help you find clear, "
            "accurate answers from official college documents—such as attendance rules, "
            "examination policies, placement criteria, hostel guidelines, and circulars. "
            "What would you like to know?"
        ),
        "casual": (
            "I'm CampusMind AI, your college assistant—here and ready to help! "
            "Ask me any question about college regulations, attendance requirements, "
            "examinations, placements, fees, or campus services, and I'll answer using "
            "your institution's official documents."
        ),
        "identity": (
            "I'm CampusMind AI, a college assistant designed to answer your academic and "
            "administrative questions using official college documents with traceable document "
            "and page citations. Feel free to ask about attendance policies, exam rules, "
            "placement eligibility, hostel guidelines, scholarships, or campus services."
        ),
        "gratitude": (
            "You're welcome! I'm CampusMind AI, your college assistant—let me know "
            "anytime you have questions about college policies or official documents."
        ),
        "farewell": (
            "Goodbye! Reach out anytime whenever you need help from CampusMind AI with "
            "college policies or campus documents."
        ),
    }

    def __init__(self, db: Session):
        self.db = db
        self.workflow = self._build_graph()

    @staticmethod
    def _route_after_understanding(state: AgentState) -> str:
        if state.get("intent") == "conversational":
            return "conversational"
        if BmsitKnowledgeLookup.lookup(state.get("query", "")):
            return "preloaded"
        return "rag"

    @classmethod
    def _respond_preloaded(cls, state: AgentState) -> Dict[str, Any]:
        entry = BmsitKnowledgeLookup.lookup(state.get("query", ""))
        if not entry:
            return {}
        answer = f"{entry['answer']}\n\nSource: {entry['source']}."
        step = f"Answered from verified preloaded BMSIT&M knowledge base (id={entry['id']})"
        return {
            "evidences": [],
            "context_evidences": [],
            "citations": [],
            "policy_conflicts": [],
            "unsupported_claims": [],
            "verified_claim_count": 1,
            "verification_passed": True,
            "answer_status": "grounded",
            "final_answer": answer,
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }

    @classmethod
    def _respond_conversational(cls, state: AgentState) -> Dict[str, Any]:
        subtype = QueryUnderstandingAgent.classify_conversational(
            state.get("query", ""),
            state.get("entities", []),
        ) or "casual"
        reply = cls.CONVERSATIONAL_RESPONSES.get(
            subtype,
            cls.CONVERSATIONAL_RESPONSES["casual"],
        )
        step = f"Handled conversational query ({subtype}) directly without invoking document retrieval"
        return {
            "evidences": [],
            "context_evidences": [],
            "citations": [],
            "policy_conflicts": [],
            "unsupported_claims": [],
            "verified_claim_count": 0,
            "verification_passed": True,
            "answer_status": "clarification",
            "final_answer": reply,
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }

    def _build_graph(self):
        graph = StateGraph(AgentState)

        # Worker instance
        retrieval_worker = RetrievalWorkerAgent(self.db)

        # Register nodes
        graph.add_node("understand", QueryUnderstandingAgent.execute)
        graph.add_node("respond_conversational", self._respond_conversational)
        graph.add_node("respond_preloaded", self._respond_preloaded)
        graph.add_node("plan", QueryPlanningAgent.execute)
        graph.add_node("retrieve", retrieval_worker.execute)
        graph.add_node("select_evidence", EvidenceSelectionAgent.execute)
        graph.add_node("reason", ReasoningAgent.execute)
        graph.add_node("check_policy", PolicyComparisonAgent.execute)
        graph.add_node("verify", VerificationAgent.execute)
        graph.add_node("compose", ResponseComposerAgent.execute)

        # Conditional routing: conversational -> Priority 1 preloaded KB -> Priority 2 RAG
        graph.add_edge(START, "understand")
        graph.add_conditional_edges(
            "understand",
            self._route_after_understanding,
            {
                "conversational": "respond_conversational",
                "preloaded": "respond_preloaded",
                "rag": "plan",
            },
        )
        graph.add_edge("respond_conversational", END)
        graph.add_edge("respond_preloaded", END)
        graph.add_edge("plan", "retrieve")
        graph.add_edge("retrieve", "select_evidence")
        graph.add_edge("select_evidence", "reason")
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
        academic_year: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> AgentState:
        initial_state: AgentState = {
            "query": query,
            "conversation_history": conversation_history or [],
            "department_id": department_id,
            "document_category": document_category,
            "academic_year": academic_year,
            "intent": "policy_inquiry",
            "query_subject": "general",
            "expected_answer_type": "rule",
            "preferred_categories": [],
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
