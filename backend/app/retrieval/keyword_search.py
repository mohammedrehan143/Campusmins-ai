import re
from typing import List, Optional
from sqlalchemy.orm import Session
from app.database.models import Document, DocumentChunk

class KeywordSearchResult:
    def __init__(
        self,
        chunk_id: str,
        document_id: str,
        content: str,
        page_number: int,
        section_title: str,
        document_title: str,
        document_version: str,
        document_category: str,
        academic_year: str,
        keyword_score: float,
        document_status: str = "active",
    ):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.content = content
        self.page_number = page_number
        self.section_title = section_title
        self.document_title = document_title
        self.document_version = document_version
        self.document_category = document_category
        self.academic_year = academic_year
        self.keyword_score = keyword_score
        self.document_status = document_status

class KeywordSearchEngine:
    """Full-text keyword and BM25-style lexical search engine."""

    STOPWORDS = {
        "a", "an", "the", "in", "on", "at", "by", "for", "with", "about",
        "against", "between", "into", "through", "during", "before", "after",
        "above", "below", "to", "from", "up", "down", "is", "are", "was", "were",
        "be", "been", "being", "have", "has", "had", "do", "does", "did", "can",
        "could", "should", "would", "what", "which", "who", "whom", "whose",
        "when", "where", "why", "how", "this", "that", "these", "those",
        "mentioned", "document", "documents", "belong", "please", "tell", "give"
    }

    SYNONYMS = {
        "income": ["annual", "rs", "rupees", "inr", "family", "earnings"],
        "issued": ["issue", "tahsildar", "authority", "date", "signed", "certified"],
        "issue": ["issued", "tahsildar", "authority", "date", "signed"],
        "financial": ["year", "valid", "validity", "years", "fy"],
        "year": ["years", "valid", "validity", "financial", "ay"],
        "eligible": ["eligibility", "criteria", "allowed", "minimum"],
        "eligibility": ["eligible", "criteria", "allowed", "minimum"],
        "backlog": ["backlogs", "arrear", "arrears", "supplementary"],
        "backlogs": ["backlog", "arrear", "arrears", "supplementary"],
        "attendance": ["minimum", "shortage", "condonation", "eligibility", "required", "percentage", "detention"],
        "medical": ["condonation", "shortage", "leave", "attendance", "certificate"],
        "leave": ["medical", "condonation", "duty", "attendance"],
        "sit": ["eligible", "eligibility", "appear", "write", "examination", "exam"],
        "write": ["eligible", "eligibility", "appear", "examination", "exam"],
        "fail": ["supplementary", "backlog", "arrear", "re-register", "reappear"],
        "revaluation": ["photocopy", "re-evaluation", "answer", "scripts"],
    }

    def search(
        self,
        db: Session,
        query: str,
        top_k: int = 15,
        department_id: Optional[str] = None,
        document_category: Optional[str] = None,
        academic_year: Optional[str] = None
    ) -> List[KeywordSearchResult]:
        # Tokenize query, normalize comma-formatted numbers (e.g. 1,20,000 -> 120000), filter stopwords
        normalized_query = re.sub(r"(?<=\d),(?=\d)", "", query.lower())
        raw_tokens = re.findall(r"\b[a-zA-Z0-9_\-\.\%]+\b", normalized_query)
        keywords = [t for t in raw_tokens if t not in self.STOPWORDS and len(t) > 1]
        if not keywords:
            keywords = raw_tokens

        expanded_terms = []
        for kw in keywords:
            for syn in self.SYNONYMS.get(kw, []):
                if syn not in keywords and syn not in expanded_terms:
                    expanded_terms.append(syn)

        query_builder = db.query(DocumentChunk, Document).join(
            Document, Document.id == DocumentChunk.document_id
        ).filter(
            Document.processing_status == "indexed",
            Document.status != "archived",
        )

        if department_id:
            query_builder = query_builder.filter(Document.department_id == department_id)
        if document_category:
            query_builder = query_builder.filter(Document.document_category == document_category)
        if academic_year:
            query_builder = query_builder.filter(Document.academic_year == academic_year)

        rows = query_builder.all()
        scored_results = []

        exact_phrase = query.lower().strip()
        is_question_query = bool(
            exact_phrase.endswith("?")
            or re.match(
                r"^(?:what|when|where|who|whom|whose|which|why|how|is|are|was|were|do|does|did|can|could|should|would|will)\b",
                exact_phrase,
            )
        )

        for chunk, doc in rows:
            text_lower = chunk.content.lower()
            text_normalized = re.sub(r"(?<=\d),(?=\d)", "", text_lower)
            section_lower = (chunk.section_title or "").lower()
            doc_title_lower = f"{doc.title} {doc.filename}".lower()

            score = 0.0

            # Exact phrase bonus (skip when matching a repeated question prompt in Q&A sections)
            if exact_phrase and exact_phrase in text_lower and not is_question_query:
                score += 5.0

            # Match individual keywords & distinct keyword coverage
            matched_distinct = 0
            for kw in keywords:
                kw_hit = False
                if kw in section_lower:
                    score += 1.5
                    kw_hit = True
                if kw in doc_title_lower:
                    score += 1.2
                    kw_hit = True
                count = text_normalized.count(kw)
                if count > 0:
                    score += min(count * 0.5, 2.0)
                    kw_hit = True
                if kw_hit:
                    matched_distinct += 1

            if keywords and matched_distinct > 0:
                score += (matched_distinct / len(keywords)) * 2.5

            # Lighter boost for domain synonyms (helps scanned certificates & rephrased queries)
            for syn in expanded_terms:
                if syn in text_normalized:
                    score += 0.35
                elif syn in doc_title_lower:
                    score += 0.25

            if score > 0:
                scored_results.append(KeywordSearchResult(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    content=chunk.content,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title or "General",
                    document_title=doc.title,
                    document_version=doc.version or "1.0",
                    document_category=doc.document_category,
                    academic_year=doc.academic_year,
                    keyword_score=score,
                    document_status=doc.status or "active",
                ))

        scored_results.sort(key=lambda x: x.keyword_score, reverse=True)
        return scored_results[:top_k]
