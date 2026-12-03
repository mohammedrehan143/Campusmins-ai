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

    def spy_iter(file_path, file_type, on_ocr_start=None, start_page=1, cancel_event=None):
        seen_start_pages.append(start_page)
        return orig_iter(file_path, file_type, on_ocr_start=on_ocr_start, start_page=start_page, cancel_event=cancel_event)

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


def test_groq_429_with_60s_retry_after_defers_without_blocking_worker(db_session, tmp_path, monkeypatch):
    import pymupdf
    import httpx
    from app.core.config import settings
    from app.database.models import Document
    from app.ingestion import queue
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)

    pdf_path = tmp_path / "long_cooldown.pdf"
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
    monkeypatch.setattr(settings, "GROQ_LONG_COOLDOWN_THRESHOLD_SECONDS", 10.0)
    monkeypatch.setattr(settings, "GROQ_MAX_BACKOFF", 60.0)
    monkeypatch.setattr(queue, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    sleep_calls = []
    monkeypatch.setattr("app.ingestion.parser.time.sleep", lambda s: sleep_calls.append(s))

    class RetryAfter60Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, *args, **kwargs):
            return type("Resp", (), {"status_code": 429, "headers": {"Retry-After": "60"}, "text": "rate limit"})()

    monkeypatch.setattr(httpx, "Client", RetryAfter60Client)

    db_doc = Document(
        id="doc-defer-60",
        title="Deferred 60s Doc",
        filename="long_cooldown.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-defer-60",
    )
    db_session.add(db_doc)
    db_session.commit()

    try:
        delay = queue._execute_ingestion_task("doc-defer-60")
        assert delay == pytest.approx(60.0, abs=0.1)
        assert sleep_calls == []  # Worker did NOT block sleeping for 60s
        db_session.refresh(db_doc)
        assert db_doc.processing_status == "retryable"
        assert db_doc.retry_count == 1
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_groq_quota_exhausted_marks_failed_without_retrying(db_session, tmp_path, monkeypatch):
    import pymupdf
    import httpx
    from app.core.config import settings
    from app.database.models import Document
    from app.ingestion.parser import OCRProviderError
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)

    pdf_path = tmp_path / "quota_exhausted.pdf"
    src = pymupdf.open()
    p = src.new_page(width=400, height=200)
    p.insert_text((20, 50), "Quota Test")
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

    calls = {"count": 0}

    class QuotaClient:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, *args, **kwargs):
            calls["count"] += 1
            return type("Resp", (), {"status_code": 429, "headers": {}, "text": "insufficient_quota: daily limit reached"})()

    monkeypatch.setattr(httpx, "Client", QuotaClient)

    db_doc = Document(
        id="doc-quota",
        title="Quota Doc",
        filename="quota_exhausted.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-quota",
    )
    db_session.add(db_doc)
    db_session.commit()

    try:
        with pytest.raises(OCRProviderError) as exc_info:
            IngestionService.process_document(db_session, "doc-quota")
        assert exc_info.value.retryable is False
        assert calls["count"] == 1
        db_session.refresh(db_doc)
        assert db_doc.processing_status == "failed"
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_cancel_event_stops_worker_before_committing_more_pages(db_session, tmp_path):
    import threading
    import pymupdf
    from app.database.models import Document

    pdf_path = tmp_path / "cancel_doc.pdf"
    doc = pymupdf.open()
    for i in range(1, 4):
        doc.new_page().insert_text((50, 72), f"Section {i}.1 Page {i}\nPolicy text {i}.")
    doc.save(str(pdf_path))
    doc.close()

    db_doc = Document(
        id="doc-cancel",
        title="Cancel Doc",
        filename="cancel_doc.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-cancel",
    )
    db_session.add(db_doc)
    db_session.commit()

    cancel_event = threading.Event()
    cancel_event.set()
    with pytest.raises(InterruptedError):
        IngestionService.process_document(db_session, "doc-cancel", cancel_event=cancel_event)

    db_session.refresh(db_doc)
    assert db_doc.last_processed_page == 0


def test_duplicate_enqueue_is_prevented_and_migration_has_retryable(monkeypatch):
    from pathlib import Path
    from app.core.config import settings
    from app.ingestion import queue

    submitted = []
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(queue._INGESTION_EXECUTOR, "submit", lambda fn, doc_id: submitted.append(doc_id))

    try:
        assert queue.enqueue_document_ingestion("doc-dup-queue") is True
        assert queue.enqueue_document_ingestion("doc-dup-queue") is False
        assert submitted == ["doc-dup-queue"]
    finally:
        with queue._STAGE_LOCK:
            queue._ENQUEUED_IDS.discard("doc-dup-queue")
            queue._ACTIVE_STAGES.pop("doc-dup-queue", None)

    migration_path = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "20261204000000_allow_retryable_status.sql"
    sql = migration_path.read_text(encoding="utf-8")
    for status_name in ("'uploaded'", "'processing'", "'retryable'", "'indexed'", "'failed'"):
        assert status_name in sql


def test_repeated_429_defers_and_respects_active_cooldown(monkeypatch):
    import httpx
    from app.core.config import settings
    from app.ingestion.parser import _ocr_with_groq
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 5)
    monkeypatch.setattr(settings, "GROQ_INITIAL_BACKOFF", 0.05)
    monkeypatch.setattr(settings, "GROQ_MAX_BACKOFF", 20.0)
    monkeypatch.setattr(settings, "GROQ_LONG_COOLDOWN_THRESHOLD_SECONDS", 10.0)
    monkeypatch.setattr("app.ingestion.parser.time.sleep", lambda _s: None)

    calls = {"count": 0}

    class Repeated429Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, *args, **kwargs):
            calls["count"] += 1
            return type("Resp", (), {"status_code": 429, "headers": {"Retry-After": "2"}, "text": "rate limit"})()

    monkeypatch.setattr(httpx, "Client", Repeated429Client)

    try:
        # Stops after 2 consecutive 429s and defers instead of burning all 5 retries
        text, retries, err = _ocr_with_groq(b"fake-png")
        assert text == ""
        assert calls["count"] == 2
        assert err is not None and err.startswith("deferred:")

        # Subsequent call during active cooldown defers immediately without hitting Groq
        prev_calls = calls["count"]
        text2, _, err2 = _ocr_with_groq(b"fake-png")
        assert text2 == ""
        assert calls["count"] == prev_calls
        assert err2 is not None and err2.startswith("deferred:")
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_document_processing_beyond_stall_timeout_succeeds_with_progress(db_session, tmp_path, monkeypatch):
    import time
    from app.core.config import settings
    from app.database.models import Document
    from app.ingestion import queue

    monkeypatch.setattr(settings, "INGESTION_STALL_TIMEOUT_SECONDS", 0.25)
    monkeypatch.setattr(settings, "INGESTION_DOCUMENT_TIMEOUT_SECONDS", 5.0)
    monkeypatch.setattr(queue, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    db_doc = Document(
        id="doc-beyond-180",
        title="Long Progress Doc",
        filename="long.pdf",
        file_type="pdf",
        storage_path=str(tmp_path / "long.pdf"),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-beyond-180",
    )
    db_session.add(db_doc)
    db_session.commit()

    def fake_process(db, document_id, stage_callback=None, cancel_event=None, progress_callback=None):
        # Total time 0.45s > stall timeout 0.25s, but progress is reported every 0.15s
        for page_num in range(1, 4):
            time.sleep(0.15)
            if progress_callback:
                progress_callback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        doc.processing_status = "indexed"
        doc.last_processed_page = 3
        db.commit()
        return doc

    monkeypatch.setattr(queue.IngestionService, "process_document", staticmethod(fake_process))
    queue._run_isolated_ingestion("doc-beyond-180")
    db_session.refresh(db_doc)
    assert db_doc.processing_status == "indexed"
    assert db_doc.last_processed_page == 3


def test_multiple_documents_in_ingestion_queue(db_session, tmp_path, monkeypatch):
    import pymupdf
    from app.database.models import Document
    from app.ingestion import queue

    monkeypatch.setattr(queue, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    docs = []
    for idx in range(3):
        pdf_path = tmp_path / f"multi_{idx}.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((50, 72), f"Section {idx}.1 Policy\nDocument {idx} policy content.")
        doc.save(str(pdf_path))
        doc.close()
        d = Document(
            id=f"doc-multi-{idx}",
            title=f"Multi {idx}",
            filename=f"multi_{idx}.pdf",
            file_type="pdf",
            storage_path=str(pdf_path),
            document_category="general",
            academic_year="2025-2026",
            version="1.0",
            status="active",
            processing_status="uploaded",
            checksum=f"chk-multi-{idx}",
        )
        docs.append(d)

    db_session.add_all(docs)
    db_session.commit()

    for d in docs:
        assert queue.enqueue_document_ingestion(d.id) is True

    for d in docs:
        db_session.refresh(d)
        assert d.processing_status == "indexed"


def test_postgres_init_db_never_executes_alter_table(monkeypatch):
    from app.database import session as db_session_mod

    executed_sql = []

    class FakeConn:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def execute(self, stmt):
            executed_sql.append(str(stmt))

    monkeypatch.setattr(db_session_mod, "is_sqlite", False)
    monkeypatch.setattr(db_session_mod.engine, "connect", lambda: FakeConn())

    db_session_mod.init_db()
    assert executed_sql == ["SELECT 1"]
    assert not any("ALTER TABLE" in s.upper() for s in executed_sql)


def test_scanned_pdf_uses_rapidocr_locally_without_groq(db_session, tmp_path, monkeypatch):
    import pymupdf
    from app.database.models import Document, DocumentChunk
    from app.ingestion import parser

    pdf_path = tmp_path / "scanned_local.pdf"
    src = pymupdf.open()
    p = src.new_page(width=400, height=200)
    p.insert_text((20, 50), "Section 2.1 Library Hours\nLibrary is open from 8 AM to 8 PM.")
    img_bytes = p.get_pixmap(dpi=150).tobytes("png")
    src.close()

    scan = pymupdf.open()
    sp = scan.new_page(width=400, height=200)
    sp.insert_image(sp.rect, stream=img_bytes)
    scan.save(str(pdf_path))
    scan.close()

    class FakeRapidOCREngine:
        def __call__(self, _png):
            return (
                [
                    [[[10, 10], [200, 10], [200, 30], [10, 30]], "Section 2.1 Library Hours", 0.96],
                    [[[10, 40], [350, 40], [350, 60], [10, 60]], "Library is open from 8 AM to 8 PM.", 0.95],
                ],
                [0.1, 0.1],
            )

    groq_called = {"count": 0}
    monkeypatch.setenv("ENABLE_LOCAL_OCR", "true")
    monkeypatch.setattr(parser, "_get_ocr_engine", lambda: FakeRapidOCREngine())
    monkeypatch.setattr(parser, "_ocr_with_groq", lambda *_a, **_kw: (groq_called.__setitem__("count", groq_called["count"] + 1) or ("", 0, "should_not_run")))

    db_doc = Document(
        id="doc-rapidocr-local",
        title="Scanned Local",
        filename="scanned_local.pdf",
        file_type="pdf",
        storage_path=str(pdf_path),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-rapidocr-local",
    )
    db_session.add(db_doc)
    db_session.commit()

    res = IngestionService.process_document(db_session, "doc-rapidocr-local")
    assert res.processing_status == "indexed"
    assert groq_called["count"] == 0
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == "doc-rapidocr-local").all()
    assert len(chunks) >= 1
    assert "Library is open from 8 AM to 8 PM" in chunks[0].content


def test_mixed_pdf_routes_only_scanned_pages_to_rapidocr(tmp_path, monkeypatch):
    import pymupdf
    from app.ingestion import parser
    from app.ingestion.parser import DocumentParser

    pdf_path = tmp_path / "mixed.pdf"
    doc = pymupdf.open()
    # Page 1: native digital text
    doc.new_page().insert_text((40, 60), "Section 1.1 Digital Page\nStudents must carry their ID card on campus.")
    # Page 2: scanned image page
    tmp_src = pymupdf.open()
    tmp_src.new_page(width=400, height=200).insert_text((20, 60), "Scanned Page 2 Rule")
    img_bytes = tmp_src[0].get_pixmap(dpi=120).tobytes("png")
    tmp_src.close()
    p2 = doc.new_page(width=400, height=200)
    p2.insert_image(p2.rect, stream=img_bytes)
    # Page 3: native digital text
    doc.new_page().insert_text((40, 60), "Section 3.1 Digital End\nHostel curfew is 10:00 PM.")
    doc.save(str(pdf_path))
    doc.close()

    ocr_calls = {"count": 0}

    class FakeEngine:
        def __call__(self, _png):
            ocr_calls["count"] += 1
            return ([[[[10, 10], [200, 10], [200, 30], [10, 30]], "Scanned Page 2 Rule applies to all students.", 0.94]], [0.1])

    monkeypatch.setenv("ENABLE_LOCAL_OCR", "true")
    monkeypatch.setattr(parser, "_get_ocr_engine", lambda: FakeEngine())

    pages = DocumentParser.parse(str(pdf_path), "pdf")
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert pages[0].ocr_provider == "native_pdf"
    assert pages[1].ocr_provider == "rapidocr"
    assert pages[2].ocr_provider == "native_pdf"
    assert ocr_calls["count"] == 1


def test_rapidocr_failure_falls_back_to_groq_and_quota_exhausted_preserves_prior_pages(db_session, tmp_path, monkeypatch):
    import pymupdf
    import httpx
    from app.core.config import settings
    from app.database.models import Document, DocumentChunk
    from app.ingestion import parser
    from app.ingestion.parser import OCRProviderError
    from app.services.groq_rate_limiter import groq_rate_limiter

    groq_rate_limiter.reset()
    groq_rate_limiter.configure(max_concurrent=1, min_interval_seconds=0.0)

    # Case A: RapidOCR fails -> Groq succeeds
    pdf_a = tmp_path / "fallback_a.pdf"
    src = pymupdf.open()
    src.new_page(width=400, height=200).insert_text((20, 50), "Scanned A")
    img_bytes = src[0].get_pixmap(dpi=100).tobytes("png")
    src.close()
    scan = pymupdf.open()
    scan.new_page(width=400, height=200).insert_image(scan.new_page(width=400, height=200).rect if False else pymupdf.Rect(0, 0, 400, 200), stream=img_bytes)
    scan.save(str(pdf_a))
    scan.close()

    class BrokenEngine:
        def __call__(self, _png):
            raise RuntimeError("ONNX failure")

    class OkGroqClient:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, *args, **kwargs):
            return type("Resp", (), {
                "status_code": 200,
                "headers": {},
                "json": lambda self: {"choices": [{"message": {"content": "Groq fallback extracted attendance policy."}}]},
            })()

    monkeypatch.setenv("ENABLE_LOCAL_OCR", "true")
    monkeypatch.setattr(parser, "_get_ocr_engine", lambda: BrokenEngine())
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(httpx, "Client", OkGroqClient)

    try:
        text, prov, _ = parser._ocr_png_bytes_with_meta(img_bytes)
        assert prov == "groq_vision"
        assert "Groq fallback extracted" in text

        # Case B: Mixed PDF where page 1 is native, page 2 hits Groq quota exhausted -> page 1 chunk remains persisted
        pdf_b = tmp_path / "mixed_quota.pdf"
        doc_b = pymupdf.open()
        doc_b.new_page().insert_text((40, 60), "Section 1.1 Native Policy\nNative page 1 must be preserved.")
        p2 = doc_b.new_page(width=400, height=200)
        p2.insert_image(p2.rect, stream=img_bytes)
        doc_b.save(str(pdf_b))
        doc_b.close()

        class QuotaClient:
            def __init__(self, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def post(self, *args, **kwargs):
                return type("Resp", (), {"status_code": 429, "headers": {}, "text": "insufficient_quota: daily limit"})()

        monkeypatch.setattr(httpx, "Client", QuotaClient)
        db_doc = Document(
            id="doc-mixed-quota",
            title="Mixed Quota",
            filename="mixed_quota.pdf",
            file_type="pdf",
            storage_path=str(pdf_b),
            document_category="general",
            academic_year="2025-2026",
            version="1.0",
            status="active",
            processing_status="uploaded",
            checksum="chk-mixed-quota",
        )
        db_session.add(db_doc)
        db_session.commit()

        with pytest.raises(OCRProviderError) as exc_info:
            IngestionService.process_document(db_session, "doc-mixed-quota")
        assert exc_info.value.retryable is False
        db_session.refresh(db_doc)
        assert db_doc.processing_status == "failed"
        assert db_doc.last_processed_page == 1
        preserved = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == "doc-mixed-quota").all()
        assert len(preserved) == 1
        assert preserved[0].page_number == 1
        assert "Native page 1 must be preserved" in preserved[0].content
    finally:
        groq_rate_limiter.configure(None, None)
        groq_rate_limiter.reset()


def test_quality_validation_checks():
    from app.ingestion.parser import _evaluate_text_quality

    assert _evaluate_text_quality("")[0] is False
    assert _evaluate_text_quality("   \n\t  ")[0] is False
    assert _evaluate_text_quality("aaaaaaaaaaaaaaa")[0] is False
    assert _evaluate_text_quality("Low confidence text here", mean_confidence=0.20)[0] is False
    # Short meaningful text should NOT be discarded by an arbitrary 30-char threshold
    assert _evaluate_text_quality("Page 2: Approved")[0] is True
    assert _evaluate_text_quality("Fee: Rs. 5000", mean_confidence=0.92)[0] is True
