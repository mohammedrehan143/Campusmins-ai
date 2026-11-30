from typing import List, Dict, Any, Optional
from typing_extensions import TypedDict

class SubQuery(TypedDict):
    sub_query: str
    target_category: Optional[str]

class RetrievedEvidence(TypedDict):
    chunk_id: str
    document_id: str
    content: str
    page_number: int
    section_title: str
    document_title: str
    document_version: str
    document_category: str
    academic_year: str
    score: float

class AgentCitation(TypedDict):
    document_id: str
    document_title: str
    page_number: int
    section_title: Optional[str]
    relevance_score: float
    snippet: str
    academic_year: Optional[str]
    version: Optional[str]

class AgentState(TypedDict):
    query: str
    department_id: Optional[str]
    document_category: Optional[str]
    academic_year: Optional[str]
    intent: str
    entities: List[str]
    is_multi_hop: bool
    sub_queries: List[SubQuery]
    evidences: List[RetrievedEvidence]
    reasoning_summary: str
    policy_conflicts: List[Dict[str, Any]]
    verification_passed: bool
    unsupported_claims: List[str]
    answer_status: str  # 'grounded', 'unsupported', 'conflicting', 'clarification'
    final_answer: str
    citations: List[AgentCitation]
    reasoning_steps: List[str]
