import hashlib
import math
from typing import List
from app.core.config import settings
from app.core.logging import logger

class EmbeddingGenerator:
    """Embedding generator with Gemini API support and local fallback."""

    DIMENSION = 768

    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.EMBEDDING_MODEL

    def generate_embedding(self, text: str, task_type: str = "retrieval_document") -> List[float]:
        embeddings = self.generate_batch([text], task_type=task_type)
        return embeddings[0] if embeddings else [0.0] * self.DIMENSION

    def generate_batch(self, texts: List[str], task_type: str = "retrieval_document") -> List[List[float]]:
        if not texts:
            return []

        if self.api_key and self.api_key != "your_gemini_api_key_here":
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                
                results = []
                # Gemini embed_content with 768-dim output for pgvector(768)
                for text in texts:
                    try:
                        res = genai.embed_content(
                            model=self.model,
                            content=text,
                            task_type=task_type,
                            output_dimensionality=self.DIMENSION,
                        )
                    except TypeError:
                        res = genai.embed_content(
                            model=self.model,
                            content=text,
                            task_type=task_type,
                        )
                    embedding = res.get("embedding", [])
                    # Pad or truncate to 768 if needed
                    if len(embedding) < self.DIMENSION:
                        embedding.extend([0.0] * (self.DIMENSION - len(embedding)))
                    elif len(embedding) > self.DIMENSION:
                        embedding = embedding[:self.DIMENSION]
                    norm = math.sqrt(sum(x * x for x in embedding))
                    if norm > 0:
                        embedding = [x / norm for x in embedding]
                    results.append(embedding)
                return results
            except Exception as e:
                if (settings.ENVIRONMENT or "").casefold() == "production":
                    logger.error("[EMBEDDING] Gemini embedding failed in production (%s)", type(e).__name__)
                    raise RuntimeError("Gemini embedding failed; refusing incompatible local vectors in production.") from e
                logger.warning("[EMBEDDING] Gemini embedding failed (%s); using local fallback outside production.", type(e).__name__)

        elif (settings.ENVIRONMENT or "").casefold() == "production":
            raise RuntimeError(
                "GEMINI_API_KEY is required in production. Local fallback vectors are not compatible with stored Gemini embeddings."
            )

        # Local deterministic normalized embedding generator (768 dimensions)
        return [self._local_deterministic_embedding(t) for t in texts]

    def _local_deterministic_embedding(self, text: str) -> List[float]:
        """Creates a stable 768-dim normalized embedding using token frequency hashing."""
        vec = [0.0] * self.DIMENSION
        tokens = text.lower().split()
        if not tokens:
            vec[0] = 1.0
            return vec

        for token in tokens:
            # Hash token into 4 dimension indices with varying sign
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            for i in range(4):
                dim = (h + i * 179) % self.DIMENSION
                weight = 1.0 if ((h >> i) & 1) else -1.0
                vec[dim] += weight

        # Normalize to unit length
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        else:
            vec[0] = 1.0
        return vec
