"""Runs the five stages in order and converts failures into safe outcomes."""
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from app.core.tri_state import Tri
from app.models.decision import EvaluationResponse, StageTrace
from app.pipeline.s1_validate import validate_input
from app.pipeline.s2_extract import extract
from app.pipeline.s3_evaluate import evaluate
from app.pipeline.s4_verify import verify
from app.pipeline.s5_respond import build_response
from app.security.redaction import safe_id

logger = logging.getLogger("careerpilot")


@dataclass
class PipelineOutcome:
    response: Optional[EvaluationResponse] = None
    errors: list[dict[str, str]] = field(default_factory=list)
    internal_error: bool = False

    @property
    def ok(self) -> bool:
        return self.response is not None


def run_pipeline(raw: Any) -> PipelineOutcome:
    # S1: validation errors are the caller's fault (-> HTTP 422 later)
    validation = validate_input(raw)
    if not validation.ok:
        return PipelineOutcome(errors=validation.errors)

    cid = safe_id(validation.request.candidate.candidate_id)
    try:
        trace = [StageTrace(
            stage="S1_validate", status="OK",
            detail=f"Input valid; {len(validation.missing_fields)} optional candidate field(s) not provided",
        )]

        extraction = extract(validation.request)                                   # S2
        n_inj = len(extraction.injection_flags)
        n_con = len(extraction.contradiction_flags)
        trace.append(StageTrace(
            stage="S2_extract", status="FLAGGED" if (n_inj or n_con) else "OK",
            detail=(f"{len(extraction.requirements)} requirement(s) extracted; "
                    f"{n_inj} injection flag(s); {n_con} job contradiction(s)"),
        ))

        evaluation = evaluate(extraction)                                          # S3
        counts = {s: sum(1 for e in evaluation.evidence if e.status == s) for s in Tri}
        trace.append(StageTrace(
            stage="S3_evaluate", status="OK",
            detail=(f"{counts[Tri.PASS]} PASS, {counts[Tri.FAIL]} FAIL, {counts[Tri.UNKNOWN]} UNKNOWN; "
                    f"evaluator decision {evaluation.decision.value}"),
        ))

        verification = verify(extraction, evaluation.evidence, evaluation.decision)  # S4
        trace.append(StageTrace(
            stage="S4_verify",
            status="OK" if verification.agreed else "DOWNGRADED",
            detail=("Independent recomputation agrees" if verification.agreed
                    else f"{len(verification.issues)} issue(s) found; decision forced to NEEDS_REVIEW"),
        ))

        response = build_response(extraction, evaluation.evidence, verification, trace)  # S5
    except Exception as exc:
        # Log the type + hashed id only. Never the message, which may contain candidate data.
        logger.error("pipeline failure type=%s candidate=%s", type(exc).__name__, cid)
        return PipelineOutcome(
            errors=[{"field": "body", "message": "Internal evaluation error"}],
            internal_error=True,
        )

    logger.info("evaluated candidate=%s decision=%s verifier_agreed=%s flags=%d",
                cid, response.decision.value, response.verifier_agreed, len(response.security_flags))
    return PipelineOutcome(response=response)