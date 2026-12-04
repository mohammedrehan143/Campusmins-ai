import math
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.database.models import Document, DocumentChunk
from app.ingestion.embedder import EmbeddingGenerator

class VectorSearchResult:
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
        similarity_score: float,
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
        self.similarity_score = similarity_score
        self.document_status = document_status

class VectorSearchEngine:
    """Semantic vector search using pgvector or local cosine similarity."""

    def __init__(self):
        self.embedder = EmbeddingGenerator()

    @staticmethod
    def cosine_similarity(v1: List[float], v2: List[float]) -> float:
        if not v1 or not v2 or len(v1) != len(v2):
            return 0.0
        dot = sum(a * b for a, b in zip(v1, v2))
        norm1 = math.sqrt(sum(a * a for a in v1))
        norm2 = math.sqrt(sum(b * b for b in v2))
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)

    def search(
        self,
        db: Session,
        query: str,
        top_k: int = 15,
        department_id: Optional[str] = None,
        document_category: Optional[str] = None,
        academic_year: Optional[str] = None
    ) -> List[VectorSearchResult]:
        query_embedding = self.embedder.generate_embedding(query, task_type="retrieval_query")

        # Query all non-archived indexed chunks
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
        for chunk, doc in rows:
            chunk_emb = chunk.embedding
            if isinstance(chunk_emb, list):
                sim = self.cosine_similarity(query_embedding, chunk_emb)
            else:
                sim = 0.0

            scored_results.append(VectorSearchResult(
                chunk_id=chunk.id,
                document_id=doc.id,
                content=chunk.content,
                page_number=chunk.page_number,
                section_title=chunk.section_title or "General",
                document_title=doc.title,
                document_version=doc.version or "1.0",
                document_category=doc.document_category,
                academic_year=doc.academic_year,
                similarity_score=sim,
                document_status=doc.status or "active",
            ))

        scored_results.sort(key=lambda x: x.similarity_score, reverse=True)
        return scored_results[:top_k]
