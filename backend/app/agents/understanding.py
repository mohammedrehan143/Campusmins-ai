import re
from typing import Dict, Any, List, Optional
from app.agents.state import AgentState

class QueryUnderstandingAgent:
    """Agent 1: Understands user intent, extracts academic entities, and flags multi-hop needs."""

    ACADEMIC_CATEGORIES = {
        "attendance": "academic_regulations",
        "placement": "placements",
        "placements": "placements",
        "backlog": "examination",
        "backlogs": "examination",
        "exam": "examination",
        "examination": "examination",
        "grading": "examination",
        "cgpa": "academic_regulations",
        "credits": "academic_regulations",
        "fee": "administrative",
        "fees": "administrative",
        "scholarship": "scholarships",
        "hostel": "campus_life",
        "circular": "circulars",
        "notice": "circulars"
    }

    ACADEMIC_CATEGORIES.update({
        "hostel": "campus_life",
        "library": "student_services",
        "portal": "student_services",
        "bonafide": "student_services",
        "certificate": "student_services",
        "emergency": "student_services",
        "milestone": "academic_calendar",
        "semester": "academic_calendar",
    })

    INSTITUTIONAL_HINTS = {
        "policy", "policies", "rule", "rules", "regulation", "regulations",
        "document", "documents", "pdf", "syllabus", "curriculum", "college",
        "campus", "admission", "admissions", "timetable", "schedule", "calendar",
        "holiday", "holidays", "faculty", "department", "departments", "marks",
        "grade", "grades", "percentage", "minimum", "eligibility", "eligible",
        "deadline", "deadlines", "fine", "fines", "canteen", "transport", "bus",
        "ragging", "internship", "project", "viva", "lab", "labs", "detention",
        "condonation", "revaluation", "re-evaluation", "hall", "ticket", "tuition",
        "principal", "dean", "hod", "registrar", "warden", "income", "caste",
        "tahsildar", "bmsit",
    }

    _GREETING_PREFIX = r"(?:(?:hi+|hello+|hey+|hii+|helo|yo|hola|namaste|greetings|good\s+(?:morning|afternoon|evening|night))[,\s!.]*)"
    _IDENTITY_PATTERNS = (
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:who|what)\s+are\s+you\b"),
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:what\s+is|tell\s+me\s+about)\s+campus\s*mind(?:\s+ai)?\b"),
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:introduce\s+yourself|tell\s+me\s+about\s+yourself)\b"),
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:what\s+can\s+you\s+do|how\s+can\s+you\s+help(?:\s+me)?|what\s+do\s+you\s+do|how\s+do\s+you\s+work)\b"),
        re.compile(r"^help(?:\s+me)?$"),
    )
    _GREETING_PATTERNS = (
        re.compile(r"^(?:hi+|hello+|hey+|hii+|helo|yo|hola|namaste|greetings)(?:\s+(?:there|campus\s*mind(?:\s+ai)?|assistant|bot|friend))?$"),
        re.compile(r"^good\s+(?:morning|afternoon|evening|night)(?:\s+(?:campus\s*mind(?:\s+ai)?|there|assistant))?$"),
    )
    _CASUAL_PATTERNS = (
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:what\s+are\s+you\s+doing|what(?:'re|s|\s+is)\s+you\s+doing|what\s+are\s+u\s+doing|wyd|what(?:'s|\s+is)\s+up|whats\s+up|wassup|sup)\b.*"),
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:how\s+are\s+you(?:\s+doing)?|how\s+r\s+u|how(?:'s|\s+is)\s+it\s+going|hows\s+it\s+going|how\s+do\s+you\s+do|how\s+is\s+your\s+day)\b.*"),
        re.compile(rf"^(?:{_GREETING_PREFIX})?(?:are\s+you\s+(?:there|awake|alive|online|working|a\s+bot|an\s+ai)|you\s+there)\b.*"),
    )
    _GRATITUDE_PATTERNS = (
        re.compile(r"^(?:thanks?(?:\s+you)?(?:\s+(?:so\s+much|very\s+much|a\s+lot))?|thx|ty)$"),
        re.compile(r"^(?:ok|okay|got\s+it|cool|nice|great|awesome|sounds\s+good)$"),
    )
    _FAREWELL_PATTERNS = (
        re.compile(r"^(?:bye|goodbye|see\s+you(?:\s+later)?|take\s+care|have\s+a\s+(?:good|nice|great)\s+day)$"),
    )

    @classmethod
    def classify_conversational(cls, query: str, entities: Optional[List[str]] = None) -> Optional[str]:
        """Return conversational subtype when query is greeting/chitchat/assistant-info, else None."""
        if entities:
            return None

        cleaned = re.sub(r"[^\w\s']", " ", (query or "").lower()).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        if not cleaned:
            return None

        tokens = set(cleaned.split())
        has_institutional_hint = bool(tokens.intersection(cls.INSTITUTIONAL_HINTS))

        # Check explicit CampusMind identity questions first unless specific policy/document terms appear
        for pattern in cls._IDENTITY_PATTERNS:
            if pattern.match(cleaned) and not tokens.intersection({"policy", "policies", "rule", "rules", "document", "documents", "pdf"}):
                return "identity"

        if has_institutional_hint:
            return None

        for pattern in cls._GREETING_PATTERNS:
            if pattern.match(cleaned):
                return "greeting"
        for pattern in cls._CASUAL_PATTERNS:
            if pattern.match(cleaned):
                return "casual"
        for pattern in cls._GRATITUDE_PATTERNS:
            if pattern.match(cleaned):
                return "gratitude"
        for pattern in cls._FAREWELL_PATTERNS:
            if pattern.match(cleaned):
                return "farewell"
        return None

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        query = state["query"].strip()
        query_lower = query.lower()
        
        entities: List[str] = []
        matched_categories: List[str] = []

        for term, cat in cls.ACADEMIC_CATEGORIES.items():
            if re.search(rf"\b{re.escape(term)}\b", query_lower):
                entities.append(term)
                if cat not in matched_categories:
                    matched_categories.append(cat)

        # Detect numbers, percentages, CGPA
        percentages = re.findall(r"(?<!\w)\d+(?:\.\d+)?\s*%", query)
        numbers = re.findall(r"\b\d+\s+(?:backlog|backlogs|credits|semester|year|classes|courses)\b", query_lower)
        entities.extend(percentages)
        entities.extend(numbers)

        conversational_subtype = cls.classify_conversational(query, entities)
        if conversational_subtype:
            step = f"Analyzed query intent: 'conversational' (subtype: {conversational_subtype})"
            return {
                "intent": "conversational",
                "entities": entities,
                "is_multi_hop": False,
                "reasoning_steps": state.get("reasoning_steps", []) + [step]
            }

        # Multi-hop detection: question involves multiple distinct institutional categories or explicit conjunctions
        is_multi_hop = len(matched_categories) > 1 or (" and " in query_lower and len(entities) >= 2)
        
        intent = "policy_inquiry"
        if not entities and len(query.split()) < 4:
            intent = "general_query"
        elif "compare" in query_lower or "conflict" in query_lower or "difference" in query_lower:
            intent = "policy_comparison"

        step = f"Analyzed query intent: '{intent}' (multi-hop: {is_multi_hop}, entities: {entities})"

        return {
            "intent": intent,
            "entities": entities,
            "is_multi_hop": is_multi_hop,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
