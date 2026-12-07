"""S5 - Final structured response.

Builds reasons, missing qualifications and unresolved information from the
evidence, attaches confidence + counterfactuals, then redacts sensitive data.
"""
from typing import Optional

from app.core.confidence import compute_confidence
from app.core.counterfactuals import build_counterfactuals
from app.core.tri_state import Tri
from app.models.decision import Decision, EvaluationResponse, EvidenceItem, Severity, StageTrace
from app.pipeline.s2_extract import ExtractionResult
from app.pipeline.s4_verify import VerificationResult
from app.security.redaction import redact_response

_LABELS = {
    "experience:min": "minimum experience",
    "experience:max": "maximum experience",
    "education:min": "minimum education",
    "location": "location",
    "work_authorization": "work authorization",
    "notice_period": "notice period",
}


def _label(req_id: str) -> str:
    if req_id.startswith("skill:"):
        return f"skill '{req_id.split(':', 1)[1]}'"
    if req_id.startswith("restriction:"):
        return f"restriction '{req_id.split(':', 1)[1]}'"
    return _LABELS.get(req_id, req_id)


def _detail(e: EvidenceItem) -> str:
    parts = []
    if e.observed:
        parts.append(f"found {e.observed}")
    if e.expected:
        parts.append(f"required {e.expected}")
    return f" ({'; '.join(parts)})" if parts else ""


def build_response(
    extraction: ExtractionResult,
    evidence: list[EvidenceItem],
    verification: VerificationResult,
    trace: Optional[list[StageTrace]] = None,
) -> EvaluationResponse:
    
    decision = verification.final_decision
    flags = extraction.security_flags
    confidence = compute_confidence(decision, evidence, flags)

    stages = list(trace or []) + [StageTrace(
        stage="S5_respond", status="OK",
        detail=f"Final decision {decision.value}; confidence {confidence.final:.2f}; sensitive data redacted",
    )]

    hard = [e for e in evidence if e.severity == Severity.HARD]
    hard_fail = [e for e in hard if e.status == Tri.FAIL]
    hard_unknown = [e for e in hard if e.status == Tri.UNKNOWN]
    hard_pass = [e for e in hard if e.status == Tri.PASS]
    soft = [e for e in evidence if e.severity == Severity.SOFT]

    # --- reasons ---
    reasons: list[str] = []
    if not verification.agreed:
        reasons.append("Automatic verification found inconsistencies, so the case was routed to human review.")
    elif extraction.contradiction_flags:
        reasons.append("The job description contains contradictory requirements, so a reliable decision "
                       "is not possible without clarification.")
    elif decision == Decision.ELIGIBLE:
        reasons.append(f"All {len(hard)} mandatory requirement(s) are met.")
    elif decision == Decision.NOT_ELIGIBLE:
        names = ", ".join(_label(e.requirement) for e in hard_fail)
        reasons.append(f"{len(hard_fail)} mandatory requirement(s) not met: {names}.")
    else:
        names = ", ".join(_label(e.requirement) for e in hard_unknown)
        reasons.append(f"No mandatory requirement failed, but information is missing or unverifiable for: "
                       f"{names or 'mandatory requirements'}.")

    for e in hard_pass:
        reasons.append(f"Meets {_label(e.requirement)}{_detail(e)}.")
    for e in hard_fail:
        reasons.append(f"Does not meet {_label(e.requirement)}{_detail(e)}.")
    for e in soft:
        if e.status == Tri.PASS:
            reasons.append(f"Preferred {_label(e.requirement)} is present.")

    if decision == Decision.NOT_ELIGIBLE and soft and confidence.soft_score > 0:
        reasons.append(f"Preferred-requirement match is {confidence.soft_score:.0%}, but mandatory "
                       f"requirements are never overridden by a matching score.")

    injected = sorted({f.field for f in flags if f.kind == "PROMPT_INJECTION"})
    if injected:
        reasons.append(f"Text resembling instructions was found in {', '.join(injected)}; "
                       f"it was removed and had no effect on the decision.")

    # --- missing qualifications ---
    missing: list[str] = []
    for e in evidence:
        if e.status != Tri.FAIL:
            continue
        if e.severity == Severity.HARD:
            missing.append(f"{_label(e.requirement)}{_detail(e)}")
        else:
            missing.append(f"{_label(e.requirement)} (preferred): not found")

    # --- unresolved information ---
    unresolved: list[str] = []
    for e in evidence:
        if e.status == Tri.UNKNOWN:
            tag = "" if e.severity == Severity.HARD else " (preferred)"
            unresolved.append(f"{_label(e.requirement)}{tag}: {e.note or 'could not be determined'}")
    for f in extraction.contradiction_flags:
        unresolved.append(f"Job description contradiction: {f.detail}")
    for issue in verification.issues:
        unresolved.append(f"Verification issue: {issue}")
    unresolved.extend(extraction.warnings)

    response = EvaluationResponse(
        candidate_id=extraction.candidate.candidate_id,
        job_id=extraction.job.job_id,
        decision=decision,
        confidence=confidence,
        reasons=reasons,
        missing_qualifications=missing,
        unresolved_information=unresolved,
        counterfactuals=build_counterfactuals(evidence, flags),
        security_flags=flags,
        evidence=evidence,
        verifier_agreed=verification.agreed,
        trace=stages,
    )
    return redact_response(response)