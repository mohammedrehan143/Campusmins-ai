import logging
import re
import sys

def setup_logging():
    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )
    # Set third party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

logger = logging.getLogger("campusmind")


def redact_sensitive_text(value: str) -> str:
    """Redact common personal identifiers before writing user text to logs."""
    value = re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", "[REDACTED_EMAIL]", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(?:USN|student\s*id|roll\s*(?:no|number)|registration\s*(?:no|number))\s*[:#-]?\s*[A-Z0-9/-]+", "[REDACTED_STUDENT_ID]", value, flags=re.IGNORECASE)
    value = re.sub(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)", "[REDACTED_PHONE]", value)
    value = re.sub(r"\bgsk_[A-Za-z0-9_-]+\b", "[REDACTED_SECRET]", value)
    return value
