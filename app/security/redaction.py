"""Prevents accidental disclosure of sensitive data in responses and logs.

Redacts emails, phone numbers, 12-digit national IDs (Aadhaar-style), SSNs,
PAN numbers, card-length numbers and common API-key / token formats.
Use redact_response() on every outgoing response and safe_id() in logs.
"""
import hashlib
import re
from typing import Any, TypeVar

from pydantic import BaseModel

_SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_\-]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}"
    r"|xox[abp]-[A-Za-z0-9\-]{10,}"
    r"|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,})\b"
)
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_DIGIT_RUN = re.compile(r"(?<!\w)\+?\d(?:[\d\s\-().]{7,22}\d)(?!\w)")

_SKIP_KEYS = {"candidate_id", "job_id"}  # identifiers the caller already knows


def _digits_sub(m: re.Match) -> str:
    text = m.group(0)
    n = len(re.sub(r"\D", "", text))
    plus = text.startswith("+")
    if n == 12 and not plus:
        return "[REDACTED_ID]"
    if 10 <= n <= 15 and (plus or n <= 12):
        return "[REDACTED_PHONE]"
    if 13 <= n <= 19:
        return "[REDACTED_CARD]"
    return text


def redact_text(text: str) -> str:
    text = _SECRET.sub("[REDACTED_SECRET]", text)
    text = _EMAIL.sub("[REDACTED_EMAIL]", text)
    text = _SSN.sub("[REDACTED_ID]", text)
    text = _PAN.sub("[REDACTED_ID]", text)
    return _DIGIT_RUN.sub(_digits_sub, text)


def safe_id(value: str) -> str:
    """Short one-way hash for logs, so raw IDs/names never hit log files."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]


def _walk(value: Any, key: str = "") -> Any:
    if isinstance(value, str):
        return value if key in _SKIP_KEYS else redact_text(value)
    if isinstance(value, list):
        return [_walk(v, key) for v in value]
    if isinstance(value, dict):
        return {k: _walk(v, k) for k, v in value.items()}
    return value


M = TypeVar("M", bound=BaseModel)


def redact_response(model: M) -> M:
    cleaned = _walk(model.model_dump(mode="json"))
    return type(model).model_validate(cleaned)