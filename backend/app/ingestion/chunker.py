import re
from typing import List, Dict, Any, Optional
from app.ingestion.parser import ParsedPage

class Chunk:
    def __init__(
        self,
        content: str,
        chunk_index: int,
        page_number: int,
        section_title: Optional[str] = None,
        token_count: int = 0,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.content = content
        self.chunk_index = chunk_index
        self.page_number = page_number
        self.section_title = section_title or "General"
        self.token_count = token_count
        self.metadata = metadata or {}

class StructuralChunker:
    """Structure-aware chunker that preserves page provenance, headings, and tables."""

    HEADING_PATTERNS = [
        re.compile(r"^(?:Section|Chapter|Article|Clause|Policy)\s+[\d\.]+", re.IGNORECASE),
        re.compile(r"^#+\s+(.+)$", re.MULTILINE),
        re.compile(r"^[A-Z0-9\.\s]{4,60}:?$"),  # ALL CAPS HEADINGS
        re.compile(r"^\d+\.\d+\s+[A-Z].*")       # 1.1 Heading
    ]

    def __init__(self, target_chunk_size: int = 400, overlap_size: int = 60):
        self.target_chunk_size = target_chunk_size
        self.overlap_size = overlap_size

    def is_heading(self, line: str) -> Optional[str]:
        cleaned = line.strip()
        if not cleaned or len(cleaned) > 100:
            return None
        for pattern in self.HEADING_PATTERNS:
            match = pattern.match(cleaned)
            if match:
                return cleaned.lstrip("#").strip().rstrip(":")
        return None

    def chunk_document(self, pages: List[ParsedPage]) -> List[Chunk]:
        chunks: List[Chunk] = []
        global_chunk_idx = 0
        current_section = "Institutional Regulations"

        for page in pages:
            lines = page.text.split("\n")
            current_buffer: List[str] = []
            current_tokens = 0

            for line in lines:
                heading = self.is_heading(line)
                if heading:
                    current_section = heading

                line_words = line.split()
                line_tokens = int(len(line_words) * 1.3) + 1

                if current_tokens + line_tokens > self.target_chunk_size and current_buffer:
                    chunk_text = "\n".join(current_buffer).strip()
                    if chunk_text:
                        chunks.append(Chunk(
                            content=chunk_text,
                            chunk_index=global_chunk_idx,
                            page_number=page.page_number,
                            section_title=current_section,
                            token_count=current_tokens,
                            metadata={"page": page.page_number, "section": current_section}
                        ))
                        global_chunk_idx += 1

                    # Overlap: keep last few lines
                    overlap_buffer = []
                    overlap_tokens = 0
                    for prev_line in reversed(current_buffer):
                        p_tokens = int(len(prev_line.split()) * 1.3) + 1
                        if overlap_tokens + p_tokens <= self.overlap_size:
                            overlap_buffer.insert(0, prev_line)
                            overlap_tokens += p_tokens
                        else:
                            break
                    current_buffer = overlap_buffer
                    current_tokens = overlap_tokens

                current_buffer.append(line)
                current_tokens += line_tokens

            # Remaining text on this page
            if current_buffer:
                chunk_text = "\n".join(current_buffer).strip()
                if chunk_text:
                    chunks.append(Chunk(
                        content=chunk_text,
                        chunk_index=global_chunk_idx,
                        page_number=page.page_number,
                        section_title=current_section,
                        token_count=current_tokens,
                        metadata={"page": page.page_number, "section": current_section}
                    ))
                    global_chunk_idx += 1

        return chunks
