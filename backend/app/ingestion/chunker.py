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
    """Structure-aware chunker that keeps page, section, sentence, and table rows together."""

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
        if not cleaned or len(cleaned) > 100 or "|" in cleaned:
            return None
        for pattern in self.HEADING_PATTERNS:
            match = pattern.match(cleaned)
            if match:
                return cleaned.lstrip("#").strip().rstrip(":")
        return None

    @staticmethod
    def _is_table_line(line: str) -> bool:
        stripped = line.strip()
        return (" | " in stripped) or stripped.startswith("|") or stripped.startswith("Row ")
    @staticmethod
    def _token_estimate(text: str) -> int:
        return max(1, int(len(text.split()) * 1.3) + 1) if text.strip() else 0

    def _split_oversized_line(self, line: str) -> List[str]:
        """Split a long extracted line at sentence boundaries; split only oversized sentences by words."""
        if self._token_estimate(line) <= self.target_chunk_size:
            return [line]

        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])", line) if part.strip()]
        if len(sentences) <= 1:
            sentences = [line.strip()]

        pieces: List[str] = []
        for sentence in sentences:
            if self._token_estimate(sentence) <= self.target_chunk_size:
                pieces.append(sentence)
                continue

            words = sentence.split()
            word_buffer: List[str] = []
            for word in words:
                candidate = " ".join([*word_buffer, word])
                if word_buffer and self._token_estimate(candidate) > self.target_chunk_size:
                    pieces.append(" ".join(word_buffer))
                    word_buffer = [word]
                else:
                    word_buffer.append(word)
            if word_buffer:
                pieces.append(" ".join(word_buffer))
        return pieces

    def chunk_document(self, pages: List[ParsedPage]) -> List[Chunk]:
        chunks: List[Chunk] = []
        global_chunk_idx = 0
        current_section = "Institutional Regulations"

        for page in pages:
            lines = (page.text or "").splitlines()
            current_buffer: List[str] = []
            current_tokens = 0
            current_buffer_has_body = False

            def flush(section: str, preserve_overlap: bool = True) -> None:
                nonlocal current_buffer, current_tokens, current_buffer_has_body, global_chunk_idx
                chunk_text = "\n".join(current_buffer).strip()
                if chunk_text:
                    token_est = self._token_estimate(chunk_text)
                    # Merge tiny trailing fragment into previous chunk on the same page/section
                    if (
                        token_est < 20
                        and chunks
                        and chunks[-1].page_number == page.page_number
                        and chunks[-1].section_title == section
                        and chunks[-1].token_count + token_est <= int(self.target_chunk_size * 1.2)
                    ):
                        chunks[-1].content = f"{chunks[-1].content}\n{chunk_text}".strip()
                        chunks[-1].token_count = self._token_estimate(chunks[-1].content)
                    else:
                        chunks.append(Chunk(
                            content=chunk_text,
                            chunk_index=global_chunk_idx,
                            page_number=page.page_number,
                            section_title=section,
                            token_count=token_est,
                            metadata={"page": page.page_number, "section": section},
                        ))
                        global_chunk_idx += 1

                overlap_buffer: List[str] = []
                overlap_tokens = 0
                if preserve_overlap:
                    for previous in reversed(current_buffer):
                        previous_tokens = self._token_estimate(previous)
                        if overlap_tokens + previous_tokens > self.overlap_size:
                            break
                        overlap_buffer.insert(0, previous)
                        overlap_tokens += previous_tokens
                current_buffer = overlap_buffer
                current_tokens = overlap_tokens
                current_buffer_has_body = any(
                    line and not self.is_heading(line) for line in current_buffer
                )

            for line in lines:
                if not line.strip():
                    # Paragraph boundaries are preserved without consuming chunk budget.
                    if current_buffer and current_buffer[-1] != "":
                        current_buffer.append("")
                    continue

                heading = self.is_heading(line)
                if heading:
                    # Flush before updating the heading so existing text retains its real section.
                    # Consecutive title/organization headings remain together with
                    # the following first content line instead of becoming tiny chunks.
                    if current_buffer_has_body:
                        flush(current_section, preserve_overlap=False)
                    current_section = heading
                for unit in self._split_oversized_line(line):
                    unit_tokens = self._token_estimate(unit)
                    if current_buffer and current_tokens + unit_tokens > self.target_chunk_size:
                        flush(current_section)
                    current_buffer.append(unit)
                    current_tokens += unit_tokens
                    if not heading:
                        current_buffer_has_body = True

            # Remaining text on this page
            if current_buffer:
                flush(current_section, preserve_overlap=False)

        return chunks
