import sys
from datetime import datetime, timedelta
import pytest

from app.core.config import settings
from app.database.models import Document, DocumentChunk, IngestionJob
from app.ingestion import job_queue
from app.workers import ingestion_worker


def test_fastapi_upload_enqueues_durable_job_without_running_ocr_in_production(client, admin_headers, db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))

    # Ensure FastAPI upload does NOT invoke IngestionService.process_document in production
    from app.ingestion.service import IngestionService
    monkeypatch.setattr(
        IngestionService,
        "process_document",
        staticmethod(lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("FastAPI must not run OCR/ingestion in production"))),
    )

    res = client.post(
        "/api/v1/documents/upload",
        headers=admin_headers,
        files={"file": ("policy.txt", b"Section 1.1 Rule\nAttendance is mandatory.", "text/plain")},
        data={"title": "Policy 2026", "document_category": "academic_regulations"},
    )
    assert res.status_code == 202
    doc_id = res.json()["id"]
    assert res.json()["processing_status"] == "uploaded"

    jobs = db_session.query(IngestionJob).filter(IngestionJob.document_id == doc_id).all()
    assert len(jobs) == 1
    assert jobs[0].status == "queued"

    # Status and listing endpoints remain responsive
    st = client.get(f"/api/v1/documents/{doc_id}/status")
    assert st.status_code == 200
    assert st.json()["processing_status"] == "uploaded"
    assert st.json()["stage"] == "pending"


def test_duplicate_enqueue_is_idempotent_in_db(db_session):
    doc = Document(
        id="doc-dup-job",
        title="Dup Job",
        filename="dup.pdf",
        file_type="pdf",
        storage_path="/tmp/dup.pdf",
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-dup-job",
    )
    db_session.add(doc)
    db_session.commit()

    j1 = job_queue.enqueue_ingestion_job(db_session, "doc-dup-job")
    j2 = job_queue.enqueue_ingestion_job(db_session, "doc-dup-job")
    assert j1 is not None and j2 is not None
    assert j1.id == j2.id
    assert db_session.query(IngestionJob).filter(IngestionJob.document_id == "doc-dup-job").count() == 1


def test_atomic_job_claim_prevents_two_workers_claiming_same_job(db_session):
    doc = Document(
        id="doc-atomic-claim",
        title="Atomic Claim",
        filename="atomic.pdf",
        file_type="pdf",
        storage_path="/tmp/atomic.pdf",
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-atomic-claim",
    )
    db_session.add(doc)
    db_session.commit()
    job_queue.enqueue_ingestion_job(db_session, "doc-atomic-claim")

    claimed_1 = job_queue.claim_next_ingestion_job(db_session, worker_id="worker-1")
    claimed_2 = job_queue.claim_next_ingestion_job(db_session, worker_id="worker-2")

    assert claimed_1 is not None
    assert claimed_1.locked_by == "worker-1"
    assert claimed_1.status == "processing"
    assert claimed_2 is None


def test_worker_processes_digital_and_scanned_pdfs_with_checkpoints(db_session, tmp_path, monkeypatch):
    import pymupdf
    from app.ingestion import parser

    monkeypatch.setattr(ingestion_worker, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    # 1. Digital PDF (no OCR)
    digital_pdf = tmp_path / "digital.pdf"
    d_pdf = pymupdf.open()
    d_pdf.new_page().insert_text((40, 60), "Section 1.1 Digital Policy\nDigital extraction requires no OCR.")
    d_pdf.save(str(digital_pdf))
    d_pdf.close()

    doc_digital = Document(
        id="doc-worker-digital",
        title="Worker Digital",
        filename="digital.pdf",
        file_type="pdf",
        storage_path=str(digital_pdf),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-worker-digital",
    )
    db_session.add(doc_digital)
    db_session.commit()
    job_queue.enqueue_ingestion_job(db_session, "doc-worker-digital")

    assert ingestion_worker.run_single_job_cycle("worker-test") is True
    db_session.refresh(doc_digital)
    assert doc_digital.processing_status == "indexed"
    job_d = db_session.query(IngestionJob).filter(IngestionJob.document_id == "doc-worker-digital").first()
    assert job_d.status == "completed"

    # 2. Scanned PDF (RapidOCR in worker)
    scanned_pdf = tmp_path / "scanned.pdf"
    src = pymupdf.open()
    src.new_page(width=400, height=200).insert_text((20, 60), "Scanned Text")
    img = src[0].get_pixmap(dpi=120).tobytes("png")
    src.close()
    s_pdf = pymupdf.open()
    sp = s_pdf.new_page(width=400, height=200)
    sp.insert_image(sp.rect, stream=img)
    s_pdf.save(str(scanned_pdf))
    s_pdf.close()

    class FakeRapidOCR:
        def __call__(self, _png):
            return ([[[[10, 10], [220, 10], [220, 30], [10, 30]], "Scanned RapidOCR rule applies.", 0.95]], [0.1])

    monkeypatch.setenv("ENABLE_LOCAL_OCR", "true")
    monkeypatch.setattr(parser, "_get_ocr_engine", lambda: FakeRapidOCR())

    doc_scanned = Document(
        id="doc-worker-scanned",
        title="Worker Scanned",
        filename="scanned.pdf",
        file_type="pdf",
        storage_path=str(scanned_pdf),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-worker-scanned",
    )
    db_session.add(doc_scanned)
    db_session.commit()
    job_queue.enqueue_ingestion_job(db_session, "doc-worker-scanned")

    assert ingestion_worker.run_single_job_cycle("worker-test") is True
    db_session.refresh(doc_scanned)
    assert doc_scanned.processing_status == "indexed"
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == "doc-worker-scanned").all()
    assert any("Scanned RapidOCR rule applies." in c.content for c in chunks)


def test_expired_lease_recovery_and_quota_exhausted_no_infinite_loop(db_session, tmp_path, monkeypatch):
    import pymupdf
    import httpx
    from app.ingestion import parser

    monkeypatch.setattr(ingestion_worker, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    # Expired lease job recovery
    doc_stale = Document(
        id="doc-stale-lease",
        title="Stale Lease",
        filename="stale.pdf",
        file_type="pdf",
        storage_path=str(tmp_path / "stale.pdf"),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="processing",
        last_processed_page=1,
        checksum="chk-stale-lease",
    )
    stale_job = IngestionJob(
        id="job-stale-lease",
        document_id="doc-stale-lease",
        status="processing",
        attempts=1,
        max_attempts=3,
        locked_by="dead-worker",
        locked_at=datetime.utcnow() - timedelta(minutes=15),
        lease_expires_at=datetime.utcnow() - timedelta(minutes=5),
    )
    db_session.add_all([doc_stale, stale_job])
    db_session.commit()

    recovered = job_queue.recover_stale_jobs(db_session)
    assert recovered == 1
    db_session.refresh(stale_job)
    db_session.refresh(doc_stale)
    assert stale_job.status == "retryable"
    assert stale_job.locked_by is None
    assert doc_stale.processing_status == "retryable"
    assert doc_stale.last_processed_page == 1

    # Clean up stale job so next test claims quota job
    stale_job.status = "completed"
    db_session.commit()

    # Groq quota exhausted -> job permanently fails (no infinite retry loop)
    src = pymupdf.open()
    src.new_page(width=400, height=200).insert_text((20, 50), "Quota")
    img = src[0].get_pixmap(dpi=100).tobytes("png")
    src.close()
    q_pdf = tmp_path / "quota.pdf"
    qp = pymupdf.open()
    qp.new_page(width=400, height=200).insert_image(pymupdf.Rect(0, 0, 400, 200), stream=img)
    qp.save(str(q_pdf))
    qp.close()

    monkeypatch.setenv("ENABLE_LOCAL_OCR", "false")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    class QuotaClient:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, *args, **kwargs):
            return type("Resp", (), {"status_code": 429, "headers": {}, "text": "insufficient_quota"})()

    monkeypatch.setattr(httpx, "Client", QuotaClient)

    doc_q = Document(
        id="doc-worker-quota",
        title="Worker Quota",
        filename="quota.pdf",
        file_type="pdf",
        storage_path=str(q_pdf),
        document_category="general",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="uploaded",
        checksum="chk-worker-quota",
    )
    db_session.add(doc_q)
    db_session.commit()
    job_queue.enqueue_ingestion_job(db_session, "doc-worker-quota")

    assert ingestion_worker.run_single_job_cycle("worker-test") is True
    db_session.refresh(doc_q)
    q_job = db_session.query(IngestionJob).filter(IngestionJob.document_id == "doc-worker-quota").first()
    assert doc_q.processing_status == "failed"
    assert q_job.status == "failed"
    assert q_job.attempts == 1
    # Subsequent cycle finds nothing retryable
    assert ingestion_worker.run_single_job_cycle("worker-test") is False


def test_fastapi_startup_does_not_import_rapidocr_and_migration_exists():
    from pathlib import Path
    import app.main as main_mod

    assert "rapidocr" not in sys.modules
    assert hasattr(main_mod, "app")

    migration = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "20261204010000_create_ingestion_jobs.sql"
    sql = migration.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS ingestion_jobs" in sql
    assert "idx_ingestion_jobs_active_doc" in sql
