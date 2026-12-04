import re
from typing import Dict, Any, List, Optional
from app.agents.state import AgentState

class QueryUnderstandingAgent:
    """Agent 1: Understands user intent, extracts academic entities, and flags multi-hop needs."""

    SPELLING_CORRECTIONS = {
        "attendence": "attendance",
        "examinaton": "examination",
        "eligiblity": "eligibility",
        "scholorship": "scholarship",
        "hostle": "hostel",
        "librery": "library",
        "placemnt": "placement",
        "condonaton": "condonation",
        "timtable": "timetable",
        "revaluaton": "revaluation",
    }

    ACADEMIC_CATEGORIES = {
        "attendance": "academic_regulations",
        "att": "academic_regulations",
        "attendence": "academic_regulations",
        "placement": "placements",
        "placements": "placements",
        "internship": "placements",
        "backlog": "examination",
        "backlogs": "examination",
        "supple": "examination",
        "supply": "examination",
        "arrear": "examination",
        "exam": "examination",
        "examination": "examination",
        "cie": "examination",
        "see": "examination",
        "grading": "examination",
        "cgpa": "academic_regulations",
        "sgpa": "academic_regulations",
        "credits": "academic_regulations",
        "fee": "administrative",
        "fees": "administrative",
        "scholarship": "scholarships",
        "scholarships": "scholarships",
        "hostel": "campus_life",
        "transport": "campus_life",
        "bus": "campus_life",
        "club": "campus_life",
        "clubs": "campus_life",
        "circular": "circulars",
        "notice": "circulars",
        "library": "student_services",
        "portal": "student_services",
        "bonafide": "student_services",
        "certificate": "student_services",
        "emergency": "student_services",
        "milestone": "academic_calendar",
        "semester": "academic_calendar",
        "timetable": "academic_calendar",
        "calendar": "academic_calendar",
        "department": "departments",
        "faculty": "departments",
        "hod": "departments",
        "admission": "admissions",
        "admissions": "admissions",
    }

    FOLLOWUP_PRONOUNS = re.compile(r"\b(?:it|that|this|they|them|those|these|its|their|same|more\s+about)\b", re.IGNORECASE)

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
    def _normalize_spelling(cls, text: str) -> str:
        def repl(match):
            word = match.group(0)
            return cls.SPELLING_CORRECTIONS.get(word.lower(), word)
        return re.sub(r"\b[a-zA-Z]+\b", repl, text)

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        query = cls._normalize_spelling(state["query"].strip())
        query_lower = query.lower()
        history = state.get("conversation_history") or []
        
        entities: List[str] = []
        matched_categories: List[str] = []

        for term, cat in cls.ACADEMIC_CATEGORIES.items():
            if re.search(rf"\b{re.escape(term)}\b", query_lower):
                entities.append(term)
                if cat not in matched_categories:
                    matched_categories.append(cat)

        # Resolve follow-up context from recent conversation turns if query uses pronouns or is very brief
        resolved_query = query
        if history and (cls.FOLLOWUP_PRONOUNS.search(query_lower) or len(query.split()) <= 5) and not entities:
            recent_user_msgs = [m.get("content", "") for m in history if m.get("role") == "user" and m.get("content")]
            if recent_user_msgs:
                last_topic = recent_user_msgs[-1].strip()
                if last_topic and last_topic.lower() != query_lower:
                    resolved_query = f"{query} (context: {last_topic[:180]})"
                    for term, cat in cls.ACADEMIC_CATEGORIES.items():
                        if re.search(rf"\b{re.escape(term)}\b", last_topic.lower()) and term not in entities:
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

        # Identify expected answer type (percentage, number, date, person, rule, comparison)
        expected_answer_type = "rule"
        if intent == "policy_comparison":
            expected_answer_type = "comparison"
        elif any(term in query_lower for term in ("percentage", "percent", "%", "how much attendance", "what attendance", "minimum attendance")):
            expected_answer_type = "percentage"
        elif any(term in query_lower for term in ("how many", "number of", "count", "maximum attempts", "cgpa", "credits", "minimum marks")):
            expected_answer_type = "number"
        elif any(term in query_lower for term in ("when", "date", "deadline", "due date", "last date", "schedule")):
            expected_answer_type = "date"
        elif any(term in query_lower for term in ("who is", "who are", "hod", "head of", "dean", "principal", "warden", "issued")):
            expected_answer_type = "person"

        # Identify main subject for downstream reranking & evidence selection
        query_subject = "general"
        if "skill lab" in query_lower:
            query_subject = "skill_lab"
        elif "revaluation" in query_lower or "photocopy" in query_lower:
            query_subject = "revaluation"
        elif "change of branch" in query_lower or "branch change" in query_lower:
            query_subject = "branch_change"
        elif "attendance" in query_lower and any(t in query_lower for t in ("exam", "eligible", "eligibility", "minimum", "required", "percentage")):
            query_subject = "exam_attendance_eligibility"
            for cat in ("academic_regulations", "examination", "attendance_policies"):
                if cat not in matched_categories:
                    matched_categories.append(cat)
        elif "placement" in query_lower:
            query_subject = "placement_eligibility"
        elif "hostel" in query_lower:
            query_subject = "hostel_rules"
        elif "library" in query_lower:
            query_subject = "library_rules"
        elif "fee" in query_lower or "tuition" in query_lower:
            query_subject = "fee_rules"
        elif "exam" in query_lower or "examination" in query_lower:
            query_subject = "examination_rules"

        step = f"Analyzed query intent: '{intent}' (subject: {query_subject}, answer_type: {expected_answer_type}, multi-hop: {is_multi_hop}, entities: {entities})"

        return {
            "query": resolved_query,
            "intent": intent,
            "query_subject": query_subject,
            "expected_answer_type": expected_answer_type,
            "preferred_categories": matched_categories,
            "entities": entities,
            "is_multi_hop": is_multi_hop,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
