"""Confidence calculation. Documented in README; constants live in config.py.

coverage   = weight of KNOWN requirements / weight of ALL requirements
             (HARD = 3, SOFT = 1; UNKNOWN counts as not known)
soft_score = weight of PASSED soft requirements / weight of all soft
             requirements (1.0 if the job has no soft requirements)
penalties  = 0.05 if any prompt-injection flag (once)
           + 0.10 if any passed requirement relied on an inferred match (once)

ELIGIBLE      = coverage * (0.80 + 0.20 * soft_score) - penalties
NOT_ELIGIBLE  = 0.90 + 0.10 * coverage      (verified HARD FAIL is decisive;
                                             no penalties apply)
NEEDS_REVIEW  = min(coverage, 0.60) - penalties
All results clamped to [0, 1].

Confidence never influences the decision. It only describes it.
"""
from app import config
from app.core.tri_state import Tri
from app.models.decision import (
    ConfidenceBreakdown, Decision, EvidenceItem, SecurityFlag, Severity,
)


def _w(item: EvidenceItem) -> int:
    return config.HARD_WEIGHT if item.severity == Severity.HARD else config.SOFT_WEIGHT


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def compute_confidence(
    decision: Decision,
    evidence: list[EvidenceItem],
    security_flags: list[SecurityFlag],
) -> ConfidenceBreakdown:
    total = sum(_w(i) for i in evidence)
    known = sum(_w(i) for i in evidence if i.status != Tri.UNKNOWN)
    coverage = known / total if total else 0.0

    soft = [i for i in evidence if i.severity == Severity.SOFT]
    soft_total = sum(_w(i) for i in soft)
    soft_pass = sum(_w(i) for i in soft if i.status == Tri.PASS)
    soft_score = soft_pass / soft_total if soft_total else 1.0

    injection = any(f.kind == "PROMPT_INJECTION" for f in security_flags)
    inferred = any(i.inferred and i.status == Tri.PASS for i in evidence)
    penalties = (config.PENALTY_INJECTION if injection else 0.0) + (
        config.PENALTY_INFERRED if inferred else 0.0
    )

    if decision == Decision.ELIGIBLE:
        final = coverage * (config.ELIGIBLE_BASE + config.ELIGIBLE_SOFT_SHARE * soft_score) - penalties
        method = "ELIGIBLE: coverage * (0.80 + 0.20 * soft_score) - penalties"
    elif decision == Decision.NOT_ELIGIBLE:
        final = config.NOT_ELIGIBLE_FLOOR + (1 - config.NOT_ELIGIBLE_FLOOR) * coverage
        penalties = 0.0
        method = "NOT_ELIGIBLE: 0.90 + 0.10 * coverage (verified hard failure, no penalties)"
    else:
        final = min(coverage, config.NEEDS_REVIEW_CAP) - penalties
        method = "NEEDS_REVIEW: min(coverage, 0.60) - penalties"

    return ConfidenceBreakdown(
        coverage=round(_clamp(coverage), 4),
        soft_score=round(_clamp(soft_score), 4),
        penalties=round(penalties, 4),
        final=round(_clamp(final), 4),
        method=method,
    )