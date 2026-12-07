"""Request/response models that exist only for the API layer."""
from pydantic import BaseModel, ConfigDict, Field

from app.models.candidate import CandidateProfile
from app.models.decision import EvaluationResponse
from app.models.job import JobDescription

MAX_BATCH_JOBS = 20


class BatchEvaluateRequest(BaseModel):
    """One candidate evaluated against several jobs."""
    model_config = ConfigDict(extra="forbid")

    candidate: CandidateProfile
    jobs: list[JobDescription] = Field(min_length=1, max_length=MAX_BATCH_JOBS)


class BatchSummary(BaseModel):
    total: int
    eligible: int
    needs_review: int
    not_eligible: int


class BatchEvaluationResponse(BaseModel):
    candidate_id: str
    summary: BatchSummary
    # Ordered ELIGIBLE -> NEEDS_REVIEW -> NOT_ELIGIBLE. Ordering is presentation
    # only and never influences any individual decision.
    results: list[EvaluationResponse]