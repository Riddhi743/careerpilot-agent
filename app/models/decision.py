"""Decision, evidence and API request/response models."""
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.core.tri_state import Tri
from app.models.candidate import CandidateProfile
from app.models.job import JobDescription


class Decision(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class Severity(str, Enum):
    HARD = "HARD"   # mandatory: can never be overridden by score
    SOFT = "SOFT"   # preferred: affects confidence only


class EvidenceItem(BaseModel):
    """One checked requirement. The verifier re-derives the decision
    from a list of these alone."""
    requirement: str
    severity: Severity
    status: Tri
    source_field: str
    observed: Optional[str] = None
    expected: Optional[str] = None
    inferred: bool = False   # True if value was derived (e.g. via skill synonym)
    note: Optional[str] = None


class Counterfactual(BaseModel):
    requirement: str
    action: str   # e.g. "Provide work authorization information"


class SecurityFlag(BaseModel):
    field: str
    kind: str     # e.g. "PROMPT_INJECTION", "JD_CONTRADICTION"
    detail: str


class ConfidenceBreakdown(BaseModel):
    coverage: float = Field(ge=0, le=1)
    soft_score: float = Field(ge=0, le=1)
    penalties: float = Field(ge=0)
    final: float = Field(ge=0, le=1)
    method: str

class StageTrace(BaseModel):
    stage: str
    status: str     # OK | FLAGGED | DOWNGRADED
    detail: str     # counts only, never candidate data


class EvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate: CandidateProfile
    job: JobDescription


class EvaluationResponse(BaseModel):
    candidate_id: str
    job_id: str
    decision: Decision
    confidence: ConfidenceBreakdown
    reasons: list[str]
    missing_qualifications: list[str]
    unresolved_information: list[str]
    counterfactuals: list[Counterfactual]
    security_flags: list[SecurityFlag]
    evidence: list[EvidenceItem]
    verifier_agreed: bool
    trace: list[StageTrace] = Field(default_factory=list)