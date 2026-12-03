import base64
import csv
import io
import os
import random
import threading
import time
import httpx
from typing import Iterator, List, Optional, Callable, Tuple
from app.core.config import settings
from app.core.logging import logger
from app.services.groq_rate_limiter import groq_rate_limiter

_OCR_LOCK = threading.Lock()
_OCR_ENGINE = None


class OCRProviderError(RuntimeError):
    """Raised when OCR is required for a scanned page and all configured providers fail."""

    def __init__(
        self,
        message: str,
        retryable: bool = True,
        provider: str = "none",
        retry_after_seconds: Optional[float] = None,
    ):
        super().__init__(message)
        self.retryable = retryable
        self.provider = provider
        self.retry_after_seconds = retry_after_seconds


def _get_ocr_engine():
    """Lazily initializes and caches the supported RapidOCR engine (CPU-only, bounded threads)."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        try:
            from rapidocr import RapidOCR
        except ImportError:
            # Backward compatibility for environments that still have the retiring package.
            from rapidocr_onnxruntime import RapidOCR
        try:
            _OCR_ENGINE = RapidOCR(
                det_use_cuda=False,
                cls_use_cuda=False,
                rec_use_cuda=False,
                intra_op_num_threads=1,
                inter_op_num_threads=1,
            )
        except TypeError:
            _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def _normalize_extracted_text(text: str) -> str:
    """Normalize horizontal whitespace while preserving line breaks and paragraph boundaries."""
    if not text:
        return ""
    normalized_lines = []
    blank_run = 0
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        line = " ".join(raw_line.split())
        if not line:
            blank_run += 1
            if blank_run <= 1 and normalized_lines:
                normalized_lines.append("")
        else:
            blank_run = 0
            normalized_lines.append(line)
    return "\n".join(normalized_lines).strip()


def _evaluate_text_quality(
    text: str,
    mean_confidence: Optional[float] = None,
) -> Tuple[bool, str]:
    """
    Validate extracted text quality without discarding short meaningful passages.
    Checks empty output, corrupted chars, meaningful char/word count, whitespace ratio,
    repeated-character artifacts, and OCR confidence when available.
    """
    if not text or not text.strip():
        return False, "empty"

    if "\x00" in text:
        return False, "null_bytes"

    stripped = text.strip()
    total_len = len(text)
    whitespace_ratio = sum(1 for c in text if c.isspace()) / float(max(1, total_len))
    if whitespace_ratio > 0.85:
        return False, "excessive_whitespace"

    replacement_count = stripped.count("\ufffd")
    if replacement_count > max(3, int(len(stripped) * 0.05)):
        return False, "corrupted_chars"

    alnum_chars = [c for c in stripped if c.isalnum()]
    alnum_count = len(alnum_chars)
    words = [w for w in stripped.split() if any(ch.isalnum() for ch in w)]

    # Allow concise meaningful lines (e.g., "Page 2: Approved" or "Fee: Rs. 5000")
    if alnum_count < 8 or (len(words) < 2 and alnum_count < 12):
        return False, "insufficient_text"

    # Detect pathological repeated-character runs (e.g., "aaaaaaaaaaaa" or "------------")
    max_run = 1
    cur_run = 1
    prev_ch = ""
    for ch in stripped:
        if not ch.isspace() and ch == prev_ch:
            cur_run += 1
            if cur_run > max_run:
                max_run = cur_run
        else:
            cur_run = 1
        prev_ch = ch
    if max_run >= 15 and max_run > int(len(stripped) * 0.4):
        return False, "repeated_characters"
    if alnum_count >= 25 and len(set(c.casefold() for c in alnum_chars)) < 4:
        return False, "low_character_diversity"

    if mean_confidence is not None and mean_confidence < 0.35:
        return False, f"low_ocr_confidence:{mean_confidence:.2f}"

    return True, "ok"


def _group_ocr_lines_with_confidence(raw_result) -> Tuple[str, Optional[float]]:
    """
    Groups OCR bounding boxes by vertical Y-center and sorts left-to-right
    so key-value labels (e.g. 'Annual Income : Rs. 66,000') remain on one line.
    Also returns mean OCR confidence when scores are present.
    """
    if not raw_result:
        return "", None
    scores: List[float] = []
    if hasattr(raw_result, "boxes") and hasattr(raw_result, "txts"):
        raw_scores = getattr(raw_result, "scores", None)
        if raw_scores is not None:
            raw_items = list(zip(raw_result.boxes, raw_result.txts, raw_scores))
        else:
            raw_items = list(zip(raw_result.boxes, raw_result.txts))
    elif isinstance(raw_result, tuple) and len(raw_result) == 2 and isinstance(raw_result[0], (list, tuple)):
        raw_items = raw_result[0]
    else:
        raw_items = raw_result

    rows = []
    for item in raw_items:
        if len(item) < 2:
            continue
        box, text = item[0], (item[1] or "").strip()
        if len(item) >= 3 and item[2] is not None:
            try:
                scores.append(float(item[2]))
            except (TypeError, ValueError):
                pass
        if not text:
            continue
        y_center = sum(p[1] for p in box) / 4.0
        x_left = min(p[0] for p in box)
        placed = False
        for row in rows:
            if abs(row["y"] - y_center) <= 14:
                row["items"].append((x_left, text))
                placed = True
                break
        if not placed:
            rows.append({"y": y_center, "items": [(x_left, text)]})
    rows.sort(key=lambda r: r["y"])
    lines = [" ".join(t for _, t in sorted(r["items"], key=lambda x: x[0])) for r in rows]
    grouped = "\n".join(line for line in lines if line.strip())
    mean_conf = (sum(scores) / len(scores)) if scores else None
    return grouped, mean_conf


def _group_ocr_lines(raw_result) -> str:
    text, _ = _group_ocr_lines_with_confidence(raw_result)
    return text


def _parse_retry_after(header_value: Optional[str]) -> Optional[float]:
    if not header_value:
        return None
    raw = str(header_value).strip()
    try:
        seconds = float(raw)
        if seconds > 0:
            return min(seconds, 3600.0)
        return None
    except (TypeError, ValueError):
        pass
    try:
        from datetime import datetime, timezone
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        if delta > 0:
            return min(delta, 3600.0)
    except Exception:
        return None
    return None


def _prepare_ocr_image(png_bytes: bytes) -> Tuple[bytes, str]:
    """Resize oversized OCR images to bound RAM and payload size; return (bytes, mime_type)."""
    max_dim = max(512, int(settings.OCR_MAX_IMAGE_DIMENSION))
    try:
        from PIL import Image

        with Image.open(io.BytesIO(png_bytes)) as img:
            width, height = img.size
            if max(width, height) > max_dim:
                scale = max_dim / float(max(width, height))
                new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                resized = img.resize(new_size, Image.Resampling.LANCZOS)
            else:
                resized = img
            buf = io.BytesIO()
            if resized.mode not in ("RGB", "L"):
                resized = resized.convert("RGB")
            resized.save(buf, format="JPEG", quality=85, optimize=True)
            if resized is not img:
                resized.close()
            return buf.getvalue(), "image/jpeg"
    except Exception:
        return png_bytes, "image/png"


def _is_quota_exhausted_response(res) -> bool:
    """Distinguish permanent/daily account quota exhaustion from temporary 429 rate limits."""
    try:
        body = (getattr(res, "text", None) or "").casefold()
    except Exception:
        return False
    return any(
        marker in body
        for marker in ("insufficient_quota", "tokens per day", "tpd", "daily limit", "billing", "quota exceeded")
    )


def _sleep_with_cancel(delay: float, cancel_event: Optional[threading.Event]) -> bool:
    """Sleep for `delay` seconds; returns False if cancelled early."""
    if cancel_event is None:
        time.sleep(delay)
        return True
    return not cancel_event.wait(timeout=delay)


def _ocr_with_groq(
    png_bytes: bytes,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[str, int, Optional[str]]:
    """
    Uses Groq Vision API via the shared GroqRateLimiter with bounded exponential
    backoff, jitter, and Retry-After handling. Defers long cooldowns without blocking
    the worker thread.
    Returns (extracted_text, retries_used, error_reason).
    """
    if not settings.GROQ_API_KEY or settings.GROQ_API_KEY == "your_groq_api_key_here":
        return "", 0, "not_configured"

    img_bytes, mime_type = _prepare_ocr_image(png_bytes)
    b64 = base64.b64encode(img_bytes).decode("ascii")
    del img_bytes

    max_retries = max(0, int(getattr(settings, "GROQ_MAX_RETRIES", settings.GROQ_OCR_MAX_RETRIES)))
    initial_backoff = max(0.5, float(getattr(settings, "GROQ_INITIAL_BACKOFF", settings.GROQ_OCR_BASE_DELAY_SECONDS)))
    max_backoff = max(initial_backoff, float(getattr(settings, "GROQ_MAX_BACKOFF", settings.GROQ_OCR_MAX_DELAY_SECONDS)))
    long_cooldown = max(1.0, float(getattr(settings, "GROQ_LONG_COOLDOWN_THRESHOLD_SECONDS", 10.0)))
    timeout = float(settings.GROQ_OCR_TIMEOUT_SECONDS)

    last_error = "unknown"
    retries_used = 0
    consecutive_429 = 0

    active_cooldown = groq_rate_limiter.remaining_cooldown()
    if active_cooldown >= long_cooldown:
        logger.warning(
            "[OCR] provider=groq active_cooldown remaining_s=%.2f (deferring job without blocking)",
            active_cooldown,
        )
        return "", retries_used, f"deferred:{active_cooldown:.2f}"

    with httpx.Client(timeout=timeout) as client:
        for attempt in range(max_retries + 1):
            if cancel_event and cancel_event.is_set():
                return "", retries_used, "cancelled"
            try:
                with groq_rate_limiter.slot(cancel_event=cancel_event):
                    if cancel_event and cancel_event.is_set():
                        return "", retries_used, "cancelled"
                    res = client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": settings.GROQ_VISION_MODEL,
                            "messages": [
                                {
                                    "role": "user",
                                    "content": [
                                        {
                                            "type": "text",
                                            "text": "Perform verbatim OCR on this scanned document. Preserve all printed text, labels, tables, numbers, currency amounts, dates, certificate numbers, and issuing authorities. Do not summarize or omit anything.",
                                        },
                                        {
                                            "type": "image_url",
                                            "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                                        },
                                    ],
                                }
                            ],
                            "temperature": 0.0,
                            "max_completion_tokens": 4096,
                        },
                    )

                if res.status_code == 200:
                    groq_rate_limiter.record_success()
                    payload = res.json()
                    choices = payload.get("choices") or []
                    if choices:
                        choice = choices[0]
                        if choice.get("finish_reason") == "length":
                            logger.warning("[OCR] provider=groq reached output token limit; page OCR may be incomplete")
                        return (choice.get("message", {}).get("content") or "").strip(), retries_used, None
                    return "", retries_used, None

                if res.status_code in (401, 403):
                    last_error = f"http_{res.status_code}_auth"
                    logger.error(
                        "[OCR] provider=groq auth_error status=%s (not retrying)",
                        res.status_code,
                    )
                    break

                if res.status_code == 429 and _is_quota_exhausted_response(res):
                    last_error = "quota_exhausted"
                    logger.error("[OCR] provider=groq quota_exhausted status=429 (not retrying)")
                    break

                if res.status_code in (429, 500, 502, 503, 504):
                    last_error = f"http_{res.status_code}"
                    if res.status_code == 429:
                        consecutive_429 += 1
                    else:
                        consecutive_429 = 0

                    retry_after = _parse_retry_after(res.headers.get("Retry-After")) if res.status_code == 429 else None
                    used_retry_after = retry_after is not None
                    if used_retry_after:
                        delay = max(0.5, retry_after)
                    else:
                        delay = min(
                            max_backoff,
                            initial_backoff * (2 ** attempt) + random.uniform(0.5, 0.5 * initial_backoff + 0.5),
                        )

                    if res.status_code == 429:
                        groq_rate_limiter.notify_rate_limit(delay)

                    # Defer long cooldowns or repeated 429s instead of blocking the worker thread
                    if res.status_code == 429 and (delay >= long_cooldown or consecutive_429 >= 2):
                        defer_delay = max(delay, long_cooldown) if consecutive_429 >= 2 and delay < long_cooldown and max_backoff >= long_cooldown else delay
                        if consecutive_429 >= 2 and defer_delay > delay:
                            groq_rate_limiter.notify_rate_limit(defer_delay)
                        logger.warning(
                            "[OCR] provider=groq deferring status=429 consecutive_429=%s delay_s=%.2f used_retry_after=%s queue_length=%s",
                            consecutive_429,
                            defer_delay,
                            used_retry_after,
                            groq_rate_limiter.queue_length,
                        )
                        return "", retries_used, f"deferred:{defer_delay:.2f}"

                    if attempt < max_retries:
                        retries_used += 1
                        logger.warning(
                            "[OCR] provider=groq status=%s attempt=%s/%s delay_s=%.2f used_retry_after=%s queue_length=%s",
                            res.status_code,
                            attempt + 1,
                            max_retries + 1,
                            delay,
                            used_retry_after,
                            groq_rate_limiter.queue_length,
                        )
                        if not _sleep_with_cancel(delay, cancel_event):
                            return "", retries_used, "cancelled"
                        continue
                    logger.warning(
                        "[OCR] provider=groq exhausted_retries status=%s retries=%s queue_length=%s",
                        res.status_code,
                        retries_used,
                        groq_rate_limiter.queue_length,
                    )
                    break

                last_error = f"http_{res.status_code}"
                logger.warning("[OCR] provider=groq non_retryable_status=%s", res.status_code)
                break

            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = type(exc).__name__
                if attempt < max_retries:
                    delay = min(
                        max_backoff,
                        initial_backoff * (2 ** attempt) + random.uniform(0.5, 0.5 * initial_backoff + 0.5),
                    )
                    retries_used += 1
                    logger.warning(
                        "[OCR] provider=groq error=%s attempt=%s/%s delay_s=%.2f used_retry_after=False queue_length=%s",
                        last_error,
                        attempt + 1,
                        max_retries + 1,
                        delay,
                        groq_rate_limiter.queue_length,
                    )
                    if not _sleep_with_cancel(delay, cancel_event):
                        return "", retries_used, "cancelled"
                    continue
                logger.warning("[OCR] provider=groq exhausted_retries error=%s retries=%s", last_error, retries_used)
                break
            except InterruptedError:
                return "", retries_used, "cancelled"
            except Exception as exc:
                last_error = type(exc).__name__
                logger.warning("[OCR] provider=groq failed error=%s", last_error)
                break

    return "", retries_used, last_error


def _ocr_png_bytes_with_meta(
    png_bytes: bytes,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[str, str, int]:
    """
    Runs optional local RapidOCR when enabled, then falls back to Groq/Gemini Vision OCR.
    Returns (text, provider_used, retries_used). Raises OCRProviderError if all configured
    providers fail with errors.
    """
    text = ""
    provider_used = "none"
    total_retries = 0
    provider_errors: List[str] = []
    deferred_delay: Optional[float] = None
    quota_exhausted = False

    # Primary local OCR: RapidOCR (CPU ONNX Runtime, single-instance reused across pages)
    use_local_ocr = os.getenv("ENABLE_LOCAL_OCR", "true").lower() != "false"
    if use_local_ocr:
        ocr_start = time.perf_counter()
        try:
            with _OCR_LOCK:
                engine = _get_ocr_engine()
                result = engine(png_bytes)
                if isinstance(result, tuple) and len(result) == 2:
                    result = result[0]
            local_text, mean_conf = _group_ocr_lines_with_confidence(result)
            local_text = _normalize_extracted_text(local_text)
            ocr_ms = int((time.perf_counter() - ocr_start) * 1000)
            is_valid, reason = _evaluate_text_quality(local_text, mean_confidence=mean_conf)
            if is_valid:
                logger.info(
                    "[OCR] selected_provider=rapidocr duration_ms=%s chars=%s confidence=%s",
                    ocr_ms,
                    len(local_text),
                    f"{mean_conf:.2f}" if mean_conf is not None else "n/a",
                )
                return local_text, "rapidocr", 0
            logger.info(
                "[OCR] provider=rapidocr rejected reason=%s duration_ms=%s confidence=%s; trying fallback",
                reason,
                ocr_ms,
                f"{mean_conf:.2f}" if mean_conf is not None else "n/a",
            )
            provider_errors.append(f"rapidocr:{reason}")
        except ImportError:
            logger.info("[OCR] provider=rapidocr unavailable; trying Vision OCR fallback")
        except Exception as e:
            ocr_ms = int((time.perf_counter() - ocr_start) * 1000)
            logger.warning("[OCR] provider=rapidocr failed duration_ms=%s error=%s", ocr_ms, type(e).__name__)
            provider_errors.append(f"rapidocr:{type(e).__name__}")
    else:
        logger.info("[OCR] Local RapidOCR disabled via ENABLE_LOCAL_OCR=false; using Vision OCR")

    # Secondary fallback: Groq Vision OCR with bounded backoff and long-cooldown deferral
    groq_start = time.perf_counter()
    groq_text, groq_retries, groq_err = _ocr_with_groq(png_bytes, cancel_event=cancel_event)
    total_retries += groq_retries
    groq_text = _normalize_extracted_text(groq_text)
    groq_valid, _ = _evaluate_text_quality(groq_text)
    if groq_valid:
        logger.info(
            "[OCR] selected_provider=groq_vision duration_ms=%s retries=%s chars=%s",
            int((time.perf_counter() - groq_start) * 1000),
            total_retries,
            len(groq_text),
        )
        return groq_text, "groq_vision", total_retries
    if groq_err == "cancelled":
        raise InterruptedError("Ingestion worker cancelled during OCR.")
    if groq_err == "quota_exhausted":
        quota_exhausted = True
        provider_errors.append("groq:quota_exhausted")
    elif groq_err and groq_err.startswith("deferred:"):
        try:
            deferred_delay = float(groq_err.split(":", 1)[1])
        except ValueError:
            deferred_delay = 60.0
        provider_errors.append("groq:429_deferred")
    elif groq_err and groq_err != "not_configured":
        provider_errors.append(f"groq:{groq_err}")

    # Gemini Vision OCR fallback
    if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_gemini_api_key_here":
        try:
            import google.generativeai as genai
            img_bytes, mime_type = _prepare_ocr_image(png_bytes)
            genai.configure(api_key=settings.GEMINI_API_KEY)
            model = genai.GenerativeModel(settings.GEMINI_OCR_MODEL)
            resp = model.generate_content([
                "Perform verbatim OCR on this scanned document. Preserve all labels, numbers, currency amounts, dates, certificate numbers, and issuing authorities. Do not invent or omit text.",
                {"mime_type": mime_type, "data": img_bytes},
            ])
            del img_bytes
            vision_text = (resp.text or "").strip()
            if len(vision_text) > len(text.strip()):
                logger.info("[OCR] selected_provider=gemini_vision retries=%s", total_retries)
                return vision_text, "gemini_vision", total_retries
        except Exception as e:
            logger.warning("[OCR] provider=gemini_vision failed error=%s", type(e).__name__)
            provider_errors.append(f"gemini:{type(e).__name__}")

    if not text.strip() and provider_errors:
        if deferred_delay is not None:
            raise OCRProviderError(
                f"Groq rate-limited; retry scheduled after {deferred_delay:.1f}s ({', '.join(provider_errors)}).",
                retryable=True,
                provider=",".join(provider_errors),
                retry_after_seconds=deferred_delay,
            )
        if quota_exhausted:
            raise OCRProviderError(
                f"OCR provider quota exhausted ({', '.join(provider_errors)}).",
                retryable=False,
                provider=",".join(provider_errors),
            )
        raise OCRProviderError(
            f"All configured OCR providers failed ({', '.join(provider_errors)}).",
            retryable=True,
            provider=",".join(provider_errors),
        )

    return text.strip(), provider_used, total_retries


def _ocr_png_bytes(png_bytes: bytes) -> str:
    text, _, _ = _ocr_png_bytes_with_meta(png_bytes)
    return text


class ParsedPage:
    def __init__(
        self,
        page_number: int,
        text: str,
        tables: List[List[List[str]]] = None,
        used_ocr: bool = False,
        ocr_provider: str = "none",
        ocr_retries: int = 0,
        total_pages: int = 1,
    ):
        self.page_number = page_number
        self.text = text
        self.tables = tables or []
        self.used_ocr = used_ocr
        self.ocr_provider = ocr_provider
        self.ocr_retries = ocr_retries
        self.total_pages = total_pages


class DocumentParser:
    """Multi-format institutional document extractor with OCR, page, and table preservation."""

    @staticmethod
    def parse(
        file_path: str,
        file_type: str,
        on_ocr_start: Optional[Callable[[], None]] = None,
    ) -> List[ParsedPage]:
        return list(DocumentParser.iter_pages(file_path, file_type, on_ocr_start=on_ocr_start))

    @staticmethod
    def iter_pages(
        file_path: str,
        file_type: str,
        on_ocr_start: Optional[Callable[[], None]] = None,
        start_page: int = 1,
        cancel_event: Optional[threading.Event] = None,
    ) -> Iterator[ParsedPage]:
        ext = file_type.lower().replace(".", "")
        if ext == "pdf":
            yield from DocumentParser._iter_pdf(
                file_path,
                on_ocr_start=on_ocr_start,
                start_page=start_page,
                cancel_event=cancel_event,
            )
            return
        elif ext in ["docx", "doc"]:
            pages = DocumentParser._parse_docx(file_path)
        elif ext in ["xlsx", "xls"]:
            pages = DocumentParser._parse_xlsx(file_path)
        elif ext == "csv":
            pages = DocumentParser._parse_csv(file_path)
        elif ext in ["txt", "md"]:
            pages = DocumentParser._parse_text(file_path)
        else:
            pages = DocumentParser._parse_text(file_path)

        total = len(pages)
        for p in pages:
            p.total_pages = total
            if p.page_number >= start_page:
                yield p

    @staticmethod
    def _parse_pdf(
        file_path: str,
        on_ocr_start: Optional[Callable[[], None]] = None,
    ) -> List[ParsedPage]:
        return list(DocumentParser._iter_pdf(file_path, on_ocr_start=on_ocr_start))

    @staticmethod
    def _iter_pdf(
        file_path: str,
        on_ocr_start: Optional[Callable[[], None]] = None,
        start_page: int = 1,
        cancel_event: Optional[threading.Event] = None,
    ) -> Iterator[ParsedPage]:
        import pymupdf
        ocr_notified = False
        doc = None
        try:
            doc = pymupdf.open(file_path)
            total_pages = len(doc)
            if total_pages == 0:
                raise ValueError("PDF file contains zero pages.")

            max_dim = max(512, int(settings.OCR_MAX_IMAGE_DIMENSION))
            base_dpi = max(120, int(getattr(settings, "OCR_RENDER_DPI", 200)))

            for page_idx in range(total_pages):
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("Ingestion worker cancelled before page extraction.")
                page_number = page_idx + 1
                if page_number < start_page:
                    continue

                page = doc[page_idx]
                native_text = _normalize_extracted_text(page.get_text("text"))
                text = native_text
                used_ocr = False
                ocr_provider = "none"
                ocr_retries = 0

                native_ok, native_reason = _evaluate_text_quality(native_text)
                has_visual_content = len(page.get_images()) > 0 or len(page.get_drawings()) > 0

                if native_ok:
                    ocr_provider = "native_pdf"
                elif has_visual_content:
                    if on_ocr_start and not ocr_notified:
                        on_ocr_start()
                        ocr_notified = True

                    # Bound rendered pixmap dimensions before allocating memory
                    rect = page.rect
                    target_scale = base_dpi / 72.0
                    longest = max(rect.width, rect.height) * target_scale
                    if longest > max_dim and max(rect.width, rect.height) > 0:
                        target_scale = max_dim / float(max(rect.width, rect.height))

                    pix = page.get_pixmap(matrix=pymupdf.Matrix(target_scale, target_scale))
                    png_bytes = pix.tobytes("png")
                    del pix
                    try:
                        ocr_text, ocr_provider, ocr_retries = _ocr_png_bytes_with_meta(
                            png_bytes,
                            cancel_event=cancel_event,
                        )
                        if ocr_text:
                            text = f"{native_text}\n{ocr_text}".strip() if native_text else ocr_text
                            used_ocr = True
                    except OCRProviderError:
                        # Preserve any meaningful native text rather than losing it if OCR fails
                        if sum(1 for c in native_text if c.isalnum()) >= 5:
                            logger.warning(
                                "[INGESTION] OCR failed on page=%s (%s) but partial native text (%s chars) preserved",
                                page_number,
                                native_reason,
                                len(native_text),
                            )
                            ocr_provider = "native_pdf_partial"
                        else:
                            raise
                    finally:
                        del png_bytes
                else:
                    ocr_provider = "native_pdf"

                tables = []
                try:
                    table_finder = page.find_tables()
                    for table in getattr(table_finder, "tables", []) or []:
                        rows = table.extract() or []
                        normalized_rows = [
                            [str(cell).strip() if cell is not None else "" for cell in row]
                            for row in rows
                        ]
                        if any(any(cell for cell in row) for row in normalized_rows):
                            tables.append(normalized_rows)
                    table_text = DocumentParser._format_tables(tables)
                    if table_text and table_text.casefold() not in text.casefold():
                        text = f"{text}\n\n{table_text}".strip()
                except Exception as e:
                    logger.debug("[INGESTION] PDF table extraction skipped page=%s error_type=%s", page_number, type(e).__name__)

                yield ParsedPage(
                    page_number=page_number,
                    text=text,
                    tables=tables,
                    used_ocr=used_ocr,
                    ocr_provider=ocr_provider,
                    ocr_retries=ocr_retries,
                    total_pages=total_pages,
                )
        except Exception as e:
            logger.error(f"Error parsing PDF {file_path}: {type(e).__name__}: {e}")
            raise
        finally:
            if doc is not None:
                doc.close()

    @staticmethod
    def _format_tables(tables: List[List[List[str]]]) -> str:
        blocks = []
        for table_index, rows in enumerate(tables, start=1):
            lines = [f"Table {table_index}:"]
            lines.extend(" | ".join(row) for row in rows if any(row))
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    @staticmethod
    def _parse_docx(file_path: str) -> List[ParsedPage]:
        import docx
        doc = docx.Document(file_path)
        paragraphs_text = []
        for p in doc.paragraphs:
            if p.text.strip():
                paragraphs_text.append(p.text.strip())

        for table_index, table in enumerate(doc.tables, start=1):
            table_rows = []
            for row in table.rows:
                # Retain empty cells so columns and values remain aligned.
                cells = [cell.text.strip().replace("\n", " / ") for cell in row.cells]
                if any(cells):
                    table_rows.append(cells)
            if table_rows:
                paragraphs_text.append(DocumentParser._format_tables([table_rows]).replace("Table 1:", f"Table {table_index}:"))

        full_text = "\n\n".join(paragraphs_text)
        chunks = full_text.split("\n\n")
        pages = []
        current_page_text = []
        current_word_count = 0
        page_num = 1

        for block in chunks:
            words = len(block.split())
            current_page_text.append(block)
            current_word_count += words
            if current_word_count > 400:
                pages.append(ParsedPage(page_number=page_num, text="\n\n".join(current_page_text)))
                page_num += 1
                current_page_text = []
                current_word_count = 0

        if current_page_text:
            pages.append(ParsedPage(page_number=page_num, text="\n\n".join(current_page_text)))

        return pages if pages else [ParsedPage(page_number=1, text="")]

    @staticmethod
    def _parse_xlsx(file_path: str) -> List[ParsedPage]:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, data_only=True)
        pages = []
        for idx, sheet_name in enumerate(wb.sheetnames):
            ws = wb[sheet_name]
            lines = [f"### Sheet: {sheet_name}"]
            for row in ws.iter_rows(values_only=True):
                non_empty = [str(val).strip() for val in row if val is not None]
                if non_empty:
                    lines.append(" | ".join(non_empty))
            sheet_text = "\n".join(lines)
            pages.append(ParsedPage(page_number=idx + 1, text=sheet_text))
        return pages

    @staticmethod
    def _parse_csv(file_path: str) -> List[ParsedPage]:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            lines = []
            for row in reader:
                if row and any(col.strip() for col in row):
                    # Keep blank fields to avoid shifting values into the wrong column.
                    lines.append(" | ".join(col.strip() for col in row))
            return [ParsedPage(page_number=1, text="\n".join(lines))]

    @staticmethod
    def _parse_text(file_path: str) -> List[ParsedPage]:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
            return [ParsedPage(page_number=1, text=content)]
