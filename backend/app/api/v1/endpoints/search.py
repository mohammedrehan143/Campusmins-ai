from typing import List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database.session import get_db
from app.retrieval.hybrid_engine import HybridRetrievalEngine
from app.schemas.chat import CitationItem

router = APIRouter()

class SearchQuery(BaseModel):
    query: str
    top_k: int = 5
    department_id: Optional[str] = None
    document_category: Optional[str] = None
    academic_year: Optional[str] = None
    use_reranker: bool = True

@router.post("", response_model=List[CitationItem])
def direct_search(
    body: SearchQuery,
    db: Session = Depends(get_db)
):
    engine = HybridRetrievalEngine()
    results = engine.retrieve(
        db=db,
        query=body.query,
        top_k=body.top_k,
        department_id=body.department_id,
        document_category=body.document_category,
        academic_year=body.academic_year,
        use_reranker=body.use_reranker
    )

    items = []
    for r in results:
        items.append(CitationItem(
            document_id=r.document_id,
            document_title=r.document_title,
            page_number=r.page_number,
            section_title=r.section_title,
            relevance_score=r.rerank_score or r.rrf_score,
            snippet=r.content[:200] + ("..." if len(r.content) > 200 else ""),
            academic_year=r.academic_year,
            version=r.document_version
        ))
    return items
