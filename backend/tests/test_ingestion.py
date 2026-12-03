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


def test_small_and_multipage_text_pdf_incremental_ingestion(db_session, tmp_path):
    import pymupdf
    from app.database.models import Document, DocumentChunk

    pdf_path = tmp_path / "policy_multipage.pdf"
    doc = pymupdf.open()
    for page_num in range(1, 5):
        page = doc.new_page()
        page.insert_text((50, 72), f"Section {page_num}.1 Policy Rule\nStudents must follow rule {page_num} across semesters.")
    doc.save(str(pdf_path))
    doc.close()

    db_doc = Document(
        id="doc-pdf-multi",
        title="Multi-Page Policy",
        filename="policy_multipage.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="academic_regulations",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-multi",
    )
    db_session.add(db_doc)
    db_session.commit()

    result = IngestionService.process_document(db_session, "doc-pdf-multi")
    assert result.processing_status == "indexed"
    assert result.page_count == 4
    assert result.last_processed_page == 4
    assert result.chunk_count >= 4
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == "doc-pdf-multi").all()
    assert {c.page_number for c in chunks} == {1, 2, 3, 4}


def test_large_pdf_memory_bounded_streaming(db_session, tmp_path):
    import pymupdf
    from app.database.models import Document

    pdf_path = tmp_path / "large_handbook.pdf"
    doc = pymupdf.open()
    for page_num in range(1, 31):
        page = doc.new_page()
        body = f"Section {page_num}.1 Handbook Clause\n" + ("Institutional attendance and examination compliance applies. " * 20)
        page.insert_text((40, 50), body)
    doc.save(str(pdf_path))
    doc.close()

    db_doc = Document(
        id="doc-large-30",
        title="Large Handbook",
        filename="large_handbook.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-large-30",
    )
    db_session.add(db_doc)
    db_session.commit()

    result = IngestionService.process_document(db_session, "doc-large-30")
    assert result.processing_status == "indexed"
    assert result.page_count == 30
    assert result.last_processed_page == 30
    assert result.chunk_count >= 30


def test_ocr_image_resize_caps_dimensions():
    import io
    from PIL import Image
    from app.core.config import settings
    from app.ingestion.parser import _prepare_ocr_image

    img = Image.new("RGB", (3200, 2400), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    img.close()

    out_bytes, mime = _prepare_ocr_image(buf.getvalue())
    assert mime == "image/jpeg"
    with Image.open(io.BytesIO(out_bytes)) as resized:
        assert max(resized.size) <= settings.OCR_MAX_IMAGE_DIMENSION


def test_groq_429_retries_with_retry_after_and_succeeds(monkeypatch):
    import httpx
    from app.core.config import settings
    from app.ingestion.parser import _ocr_with_groq
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "GROQ_INITIAL_BACKOFF", 0.01)
    monkeypatch.setattr(settings, "GROQ_MAX_BACKOFF", 5.0)

    sleep_calls = []
    monkeypatch.setattr("app.ingestion.parser.time.sleep", lambda s: sleep_calls.append(s))

    attempts = {"count": 0}

    class FakeResponse:
        def __init__(self, status_code, headers=None, payload=None):
            self.status_code = status_code
            self.headers = headers or {}
            self._payload = payload or {}

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                return FakeResponse(429, headers={"Retry-After": "1.5"})
            return FakeResponse(200, payload={"choices": [{"message": {"content": "Extracted scanned policy text with 75% attendance."}}]})

    monkeypatch.setattr(httpx, "Client", FakeClient)

    try:
        text, retries, err = _ocr_with_groq(b"fake-png")
        assert err is None
        assert retries == 1
        assert len(sleep_calls) == 1
        assert sleep_calls[0] == pytest.approx(1.5, abs=0.01)
        assert "75% attendance" in text
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_ocr_provider_failure_marks_retryable_then_failed(db_session, tmp_path, monkeypatch):
    import pymupdf
    import httpx
    from app.core.config import settings
    from app.database.models import Document
    from app.ingestion.parser import OCRProviderError
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)

    pdf_path = tmp_path / "scanned_fail.pdf"
    src = pymupdf.open()
    p = src.new_page(width=400, height=200)
    p.insert_text((20, 50), "Scanned Notice: 75% attendance")
    img_bytes = p.get_pixmap(dpi=100).tobytes("png")
    src.close()

    scan = pymupdf.open()
    sp = scan.new_page(width=400, height=200)
    sp.insert_image(sp.rect, stream=img_bytes)
    scan.save(str(pdf_path))
    scan.close()

    monkeypatch.setenv("ENABLE_LOCAL_OCR", "false")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 1)
    monkeypatch.setattr(settings, "GROQ_INITIAL_BACKOFF", 0.01)
    monkeypatch.setattr(settings, "GROQ_MAX_BACKOFF", 0.05)
    monkeypatch.setattr(settings, "INGESTION_MAX_JOB_RETRIES", 1)
    monkeypatch.setattr("app.ingestion.parser.time.sleep", lambda _s: None)

    class Always429Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return type("Resp", (), {"status_code": 429, "headers": {}})()

    monkeypatch.setattr(httpx, "Client", Always429Client)

    db_doc = Document(
        id="doc-ocr-fail",
        title="Scanned Fail",
        filename="scanned_fail.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-ocr-fail",
    )
    db_session.add(db_doc)
    db_session.commit()

    try:
        with pytest.raises(OCRProviderError):
            IngestionService.process_document(db_session, "doc-ocr-fail")

        db_session.refresh(db_doc)
        assert db_doc.processing_status == "retryable"
        assert db_doc.retry_count == 1

        # Second failure exhausts INGESTION_MAX_JOB_RETRIES=1 -> permanent failed
        with pytest.raises(OCRProviderError):
            IngestionService.process_document(db_session, "doc-ocr-fail")

        db_session.refresh(db_doc)
        assert db_doc.processing_status == "failed"
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_interrupted_ingestion_resumes_from_checkpoint_and_is_idempotent(db_session, tmp_path, monkeypatch):
    import pymupdf
    from app.database.models import Document, DocumentChunk
    from app.ingestion.parser import DocumentParser

    pdf_path = tmp_path / "resume_doc.pdf"
    doc = pymupdf.open()
    for page_num in range(1, 4):
        page = doc.new_page()
        page.insert_text((40, 60), f"Section {page_num}.1 Rule\nMandatory rule {page_num} applies.")
    doc.save(str(pdf_path))
    doc.close()

    # Seed page 1 already checkpointed
    db_doc = Document(
        id="doc-resume",
        title="Resume Doc",
        filename="resume_doc.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="retryable",
        last_processed_page=1,
        retry_count=1,
        checksum="chk-resume",
    )
    existing_chunk = DocumentChunk(
        id="chunk-p1",
        document_id="doc-resume",
        content="Section 1.1 Rule\nMandatory rule 1 applies.",
        chunk_index=0,
        page_number=1,
        section_title="Section 1.1 Rule",
        token_count=10,
        metadata_json={},
        embedding=[0.1] * 768,
    )
    db_session.add_all([db_doc, existing_chunk])
    db_session.commit()

    seen_start_pages = []
    orig_iter = DocumentParser.iter_pages

    def spy_iter(file_path, file_type, on_ocr_start=None, start_page=1):
        seen_start_pages.append(start_page)
        return orig_iter(file_path, file_type, on_ocr_start=on_ocr_start, start_page=start_page)

    monkeypatch.setattr(DocumentParser, "iter_pages", staticmethod(spy_iter))

    res = IngestionService.process_document(db_session, "doc-resume")
    assert seen_start_pages == [2]
    assert res.processing_status == "indexed"
    assert res.last_processed_page == 3
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == "doc-resume").all()
    assert {c.page_number for c in chunks} == {1, 2, 3}
    # Page 1 was preserved idempotently without duplication
    assert len([c for c in chunks if c.page_number == 1]) == 1


def test_duplicate_worker_claim_is_rejected(db_session, tmp_path):
    from app.database.models import Document
    from app.ingestion.service import DuplicateProcessingError

    db_doc = Document(
        id="doc-dup-lock",
        title="Locked Doc",
        filename="locked.txt",
        file_type="txt",
        storage_path=str(tmp_path / "locked.txt"),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="processing",
        checksum="chk-lock",
    )
    db_session.add(db_doc)
    db_session.commit()

    with pytest.raises(DuplicateProcessingError):
        IngestionService.process_document(db_session, "doc-dup-lock")


def test_startup_recovery_resumes_interrupted_processing_up_to_limit(db_session, monkeypatch):
    from app.core.config import settings
    from app.database.models import Document
    from app.ingestion import queue

    doc1 = Document(
        id="doc-rec-1",
        title="Interrupted 1",
        filename="rec1.pdf",
        file_type="pdf",
        storage_path="/tmp/rec1.pdf",
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="processing",
        last_processed_page=2,
        retry_count=0,
        checksum="chk-r1",
    )
    doc2 = Document(
        id="doc-rec-2",
        title="Interrupted Exhausted",
        filename="rec2.pdf",
        file_type="pdf",
        storage_path="/tmp/rec2.pdf",
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="processing",
        last_processed_page=1,
        retry_count=3,
        checksum="chk-r2",
    )
    db_session.add_all([doc1, doc2])
    db_session.commit()

    enqueued = []
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "INGESTION_MAX_JOB_RETRIES", 3)
    monkeypatch.setattr(queue, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)
    monkeypatch.setattr(queue, "enqueue_document_ingestion", lambda doc_id: enqueued.append(doc_id) or True)

    recovered = queue.recover_pending_ingestions()
    assert recovered == 1
    assert enqueued == ["doc-rec-1"]
    db_session.refresh(doc1)
    db_session.refresh(doc2)
    assert doc1.processing_status == "retryable"
    assert doc1.retry_count == 1
    assert doc2.processing_status == "failed"


def test_shared_groq_rate_limiter_serializes_concurrent_calls():
    import threading
    import time
    from app.services.groq_rate_limiter import GroqRateLimiter

    limiter = GroqRateLimiter(max_concurrent=1, min_interval_seconds=0.05)
    active = {"now": 0, "max_seen": 0}
    timestamps = []
    lock = threading.Lock()

    def worker():
        with limiter.slot():
            with lock:
                active["now"] += 1
                active["max_seen"] = max(active["max_seen"], active["now"])
                timestamps.append(time.monotonic())
            time.sleep(0.02)
            with lock:
                active["now"] -= 1

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert active["max_seen"] == 1
    assert len(timestamps) == 3
    timestamps.sort()
    assert timestamps[1] - timestamps[0] >= 0.04
    assert timestamps[2] - timestamps[1] >= 0.04


def test_groq_500_retries_and_401_does_not_retry(monkeypatch):
    import httpx
    from app.core.config import settings
    from app.ingestion.parser import _ocr_with_groq
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 3)
    monkeypatch.setattr(settings, "GROQ_INITIAL_BACKOFF", 0.01)
    monkeypatch.setattr(settings, "GROQ_MAX_BACKOFF", 0.05)
    monkeypatch.setattr("app.ingestion.parser.time.sleep", lambda _s: None)

    try:
        # HTTP 500 should retry and succeed when Groq recovers
        attempts = {"count": 0}

        class Recover500Client:
            def __init__(self, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def post(self, *args, **kwargs):
                attempts["count"] += 1
                if attempts["count"] <= 2:
                    return type("Resp", (), {"status_code": 500, "headers": {}})()
                return type("Resp", (), {
                    "status_code": 200,
                    "headers": {},
                    "json": lambda self: {"choices": [{"message": {"content": "Recovered after 500 error on page 1."}}]},
                })()

        monkeypatch.setattr(httpx, "Client", Recover500Client)
        text, retries, err = _ocr_with_groq(b"fake-png")
        assert err is None
        assert retries == 2
        assert "Recovered after 500" in text

        # HTTP 401 should NOT retry
        auth_attempts = {"count": 0}

        class Auth401Client:
            def __init__(self, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def post(self, *args, **kwargs):
                auth_attempts["count"] += 1
                return type("Resp", (), {"status_code": 401, "headers": {}})()

        monkeypatch.setattr(httpx, "Client", Auth401Client)
        text2, retries2, err2 = _ocr_with_groq(b"fake-png")
        assert auth_attempts["count"] == 1
        assert retries2 == 0
        assert err2 == "http_401_auth"
        assert text2 == ""
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_native_pdf_bypasses_vision_ocr(db_session, tmp_path, monkeypatch):
    import pymupdf
    from app.database.models import Document
    from app.ingestion import parser

    pdf_path = tmp_path / "native_text.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Section 1.1 Native Text\nStudents must maintain 75% attendance across all registered courses.")
    doc.save(str(pdf_path))
    doc.close()

    ocr_called = {"count": 0}
    monkeypatch.setattr(parser, "_ocr_png_bytes_with_meta", lambda *_a, **_kw: (ocr_called.__setitem__("count", ocr_called["count"] + 1) or ("", "none", 0)))

    db_doc = Document(
        id="doc-native-bypass",
        title="Native Bypass",
        filename="native_text.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="academic_regulations",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-native",
    )
    db_session.add(db_doc)
    db_session.commit()

    res = IngestionService.process_document(db_session, "doc-native-bypass")
    assert res.processing_status == "indexed"
    assert ocr_called["count"] == 0


def test_one_failed_document_does_not_interrupt_other_documents(db_session, tmp_path, monkeypatch):
    import pymupdf
    from app.database.models import Document
    from app.ingestion import queue

    monkeypatch.setattr(queue, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    good_pdf = tmp_path / "good.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 72), "Section 1.1 Valid Policy\nThis valid policy document should index cleanly.")
    doc.save(str(good_pdf))
    doc.close()

    bad_doc = Document(
        id="doc-bad-missing",
        title="Missing File",
        filename="missing.pdf",
        file_type="pdf",
        storage_path=str(tmp_path / "does_not_exist.pdf"),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-bad",
    )
    good_doc = Document(
        id="doc-good-after-bad",
        title="Good Policy",
        filename="good.pdf",
        file_type="pdf",
        storage_path=str(good_pdf),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-good",
    )
    db_session.add_all([bad_doc, good_doc])
    db_session.commit()

    # Run via queue task runner; failure on bad_doc must not prevent good_doc from indexing
    queue._execute_ingestion_task("doc-bad-missing")
    queue._execute_ingestion_task("doc-good-after-bad")

    db_session.refresh(bad_doc)
    db_session.refresh(good_doc)
    assert bad_doc.processing_status == "failed"
    assert good_doc.processing_status == "indexed"
