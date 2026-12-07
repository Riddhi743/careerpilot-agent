"""S1 - Input validation.

Turns a raw request dict into a validated EvaluateRequest, or into a list of
safe error messages. Errors never echo the offending input value, so a
malicious payload can't be reflected back or leaked into logs.
"""
import json
from dataclasses import dataclass, field
from typing import Any, Optional

from pydantic import ValidationError

from app import config
from app.models.decision import EvaluateRequest

_CANDIDATE_OPTIONAL = [
    "skills", "work_experience", "education", "preferred_locations",
    "open_to_remote", "notice_period_days", "authorized_countries",
]
_MAX_ERRORS = 20


@dataclass
class ValidationResult:
    request: Optional[EvaluateRequest] = None
    errors: list[dict[str, str]] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)  # optional candidate fields not provided

    @property
    def ok(self) -> bool:
        return self.request is not None and not self.errors


def _loc(loc: tuple) -> str:
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "body"


def _fail(field_name: str, message: str) -> ValidationResult:
    return ValidationResult(errors=[{"field": field_name, "message": message}])


def validate_input(raw: Any) -> ValidationResult:
    if not isinstance(raw, dict):
        return _fail("body", "Request body must be a JSON object")

    try:
        size = len(json.dumps(raw, default=str))
    except (TypeError, ValueError, RecursionError):
        return _fail("body", "Request body is not valid JSON data")
    if size > config.MAX_REQUEST_BYTES:
        return _fail("body", f"Request body exceeds {config.MAX_REQUEST_BYTES} bytes")

    try:
        request = EvaluateRequest.model_validate(raw)
    except ValidationError as exc:
        errors = [
            {"field": _loc(e["loc"]), "message": e["msg"]}
            for e in exc.errors(include_input=False, include_url=False, include_context=False)
        ][:_MAX_ERRORS]
        return ValidationResult(errors=errors)

    missing = [
        f"candidate.{name}" for name in _CANDIDATE_OPTIONAL
        if getattr(request.candidate, name) is None
    ]
    return ValidationResult(request=request, missing_fields=missing)