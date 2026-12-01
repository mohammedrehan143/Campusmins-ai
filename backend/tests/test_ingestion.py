import pytest
from app.ingestion.parser import ParsedPage
from app.ingestion.chunker import StructuralChunker
from app.ingestion.embedder import EmbeddingGenerator
from app.ingestion.service import IngestionService

def test_structural_chunker_provenance():
    chunker = StructuralChunker(target_chunk_size=100, overlap_size=20)
    pages = [
        ParsedPage(page_number=1, text="Section 1.1 Attendance Requirements\nStudents must attend 75% of classes.\nThis is mandatory across all terms."),
        ParsedPage(page_number=2, text="Section 1.2 Medical Leave\nMedical condonation allows up to 10% exemption with doctor certificate.")
    ]
    chunks = chunker.chunk_document(pages)
    assert len(chunks) >= 2
    assert chunks[0].page_number == 1
    assert "Attendance Requirements" in chunks[0].section_title
    assert chunks[1].page_number == 2
    assert "Medical Leave" in chunks[1].section_title

def test_embedding_generator_dimensions():
    embedder = EmbeddingGenerator()
    vector = embedder.generate_embedding("Mandatory minimum attendance criteria is 75 percent.")
    assert len(vector) == 768
    # Assert unit vector norm
    norm = sum(x * x for x in vector) ** 0.5
    assert abs(norm - 1.0) < 1e-3


def test_heading_boundary_keeps_previous_chunk_section():
    pages = [ParsedPage(page_number=3, text=(
        "Section 1.1 Attendance\nStudents must maintain 75% attendance.\n"
        "Section 1.2 Medical Leave\nMedical leave requires a certificate."
    ))]
    chunks = StructuralChunker(target_chunk_size=100, overlap_size=10).chunk_document(pages)
    assert len(chunks) == 2
    assert chunks[0].section_title == "Section 1.1 Attendance"
    assert chunks[1].section_title == "Section 1.2 Medical Leave"
    assert chunks[0].page_number == chunks[1].page_number == 3


def test_long_lines_split_at_sentence_boundaries_without_losing_sentences():
    sentence_a = "Students maintain attendance for each registered theory course."
    sentence_b = "The Dean may grant medical condonation after valid documents."
    sentence_c = "The final deadline is stated in the official notice."
    chunks = StructuralChunker(target_chunk_size=12, overlap_size=4).chunk_document([
        ParsedPage(page_number=1, text=f"{sentence_a} {sentence_b} {sentence_c}")
    ])
    combined = "\n".join(chunk.content for chunk in chunks)
    for sentence in (sentence_a, sentence_b, sentence_c):
        assert sentence in combined


def test_corrupted_extraction_is_detected():
    page = ParsedPage(page_number=1, text="Bad text " + "\ufffd" * 8)
    chunks = StructuralChunker().chunk_document([page])
    with pytest.raises(ValueError, match="corrupted"):
        IngestionService._validate_extraction([page], chunks, "Corrupted file")


def test_rapidocr_dataclass_output_preserves_table_rows():
    from types import SimpleNamespace
    from app.ingestion.parser import _group_ocr_lines

    result = SimpleNamespace(
        boxes=[[[0, 10], [40, 10], [40, 25], [0, 25]], [[50, 10], [90, 10], [90, 25], [50, 25]]],
        txts=["Fee:", "Rs. 84,000"],
    )
    assert _group_ocr_lines(result) == "Fee: Rs. 84,000"
