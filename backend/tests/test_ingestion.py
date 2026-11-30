from app.ingestion.parser import ParsedPage
from app.ingestion.chunker import StructuralChunker
from app.ingestion.embedder import EmbeddingGenerator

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
