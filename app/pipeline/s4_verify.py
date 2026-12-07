"""S4 - Independent decision verification.

S3 produced evidence AND a decision. S4 does not trust either. It:
  1. checks the evidence list is complete and matches the extracted requirements
  2. recomputes the deterministic checks (experience, notice period, education,
     location, work authorization, listed skills) straight from the raw
     candidate, ignoring S3's logic
  3. re-derives the decision with its own implementation (counting, not all_of)
  4. enforces hard safety invariants

Any disagreement or issue forces NEEDS_REVIEW. S4 can never turn a decision
into ELIGIBLE; it can only downgrade it.
"""
from dataclasses import dataclass, field
from typing import Optional

from app.core.geo import norm_city, norm_country
from app.core.skills_ontology import candidate_skill_set
from app.core.tri_state import Tri
from app.models.candidate import EDU_RANK, CandidateProfile
from app.models.decision import Decision, EvidenceItem, Severity
from app.pipeline.s2_extract import ExtractionResult, Requirement

_EPS = 1e-9


@dataclass
class VerificationResult:
    agreed: bool
    final_decision: Decision
    rederived_decision: Decision
    issues: list[str] = field(default_factory=list)


def _rederive(evidence: list[EvidenceItem], has_contradictions: bool) -> Decision:
    hard = [e for e in evidence if e.severity == Severity.HARD]
    if has_contradictions or not hard:
        return Decision.NEEDS_REVIEW
    fails = sum(1 for e in hard if e.status == Tri.FAIL)
    unknowns = sum(1 for e in hard if e.status == Tri.UNKNOWN)
    if fails > 0:
        return Decision.NOT_ELIGIBLE
    if unknowns > 0:
        return Decision.NEEDS_REVIEW
    return Decision.ELIGIBLE


def _expected_location(req: Requirement, c: CandidateProfile) -> Tri:
    wanted = {norm_city(x) for x in req.params["locations"]}
    prefs = c.preferred_locations
    city_match = prefs is not None and bool(wanted & {norm_city(x) for x in prefs})
    remote_works = bool(req.params["remote_ok"]) and c.open_to_remote is True
    if city_match or remote_works:
        return Tri.PASS
    remote_still_possible = bool(req.params["remote_ok"]) and c.open_to_remote is None
    if prefs is None or remote_still_possible:
        return Tri.UNKNOWN
    return Tri.FAIL


def _expected_authorization(req: Requirement, c: CandidateProfile) -> Tri:
    country = norm_country(req.params["country"])
    sponsor_offered = req.params["sponsorship"]
    needs_sponsor = c.requires_sponsorship
    authorized_here = (None if c.authorized_countries is None
                       else country in {norm_country(x) for x in c.authorized_countries})

    if authorized_here is True and needs_sponsor is True:
        return Tri.UNKNOWN            # conflicting candidate data
    if authorized_here is False and needs_sponsor is False:
        return Tri.UNKNOWN            # conflicting candidate data
    if authorized_here is True:
        return Tri.PASS
    if authorized_here is None and needs_sponsor is not True:
        return Tri.UNKNOWN            # nothing provided
    # candidate needs sponsorship here
    if sponsor_offered is True:
        return Tri.PASS
    if sponsor_offered is False:
        return Tri.FAIL
    return Tri.UNKNOWN


def _expected_status(req: Requirement, c: CandidateProfile) -> Optional[Tri]:
    """Recompute from raw data. None = this check isn't independently recomputable."""
    months = None if c.work_experience is None else sum(e.duration_months for e in c.work_experience)

    if req.id == "experience:min":
        if months is None:
            return Tri.UNKNOWN
        return Tri.PASS if months >= req.params["years"] * 12 - _EPS else Tri.FAIL
    if req.id == "experience:max":
        if months is None:
            return Tri.UNKNOWN
        return Tri.PASS if months <= req.params["years"] * 12 + _EPS else Tri.FAIL
    if req.id == "notice_period":
        if c.notice_period_days is None:
            return Tri.UNKNOWN
        return Tri.PASS if c.notice_period_days <= req.params["days"] else Tri.FAIL
    if req.id == "education:min":
        if c.education is None:
            return Tri.UNKNOWN
        best = max((EDU_RANK[e.level] for e in c.education), default=0)
        return Tri.PASS if best >= EDU_RANK[req.params["level"]] else Tri.FAIL
    if req.id == "location":
        return _expected_location(req, c)
    if req.id == "work_authorization":
        return _expected_authorization(req, c)
    if req.id.startswith("restriction:"):
        return Tri.UNKNOWN            # unverifiable restrictions always need a human
    return None


def _check_skill(req: Requirement, ev: EvidenceItem, c: CandidateProfile) -> Optional[str]:
    cs = candidate_skill_set(c)
    direct = req.params["name"] in cs.skills
    if ev.status == Tri.PASS and not ev.inferred and not direct:
        return f"{req.id}: marked PASS as a direct match but the skill is not in the profile"
    if ev.status == Tri.FAIL and direct:
        return f"{req.id}: marked FAIL but the skill is present in the profile"
    if ev.status == Tri.FAIL and not cs.provided:
        return f"{req.id}: marked FAIL although no skills list was provided"
    if ev.status == Tri.UNKNOWN and cs.provided:
        return f"{req.id}: marked UNKNOWN although a skills list was provided"
    if ev.inferred and ev.status != Tri.PASS:
        return f"{req.id}: inferred flag set on a non-PASS result"
    return None


def verify(
    extraction: ExtractionResult,
    evidence: list[EvidenceItem],
    claimed: Decision,
) -> VerificationResult:
    issues: list[str] = []
    by_id: dict[str, EvidenceItem] = {}

    # 1. completeness and consistency of the evidence list
    for e in evidence:
        if e.requirement in by_id:
            issues.append(f"{e.requirement}: duplicate evidence entry")
        by_id[e.requirement] = e

    expected_ids = {r.id for r in extraction.requirements}
    for rid in sorted(expected_ids - by_id.keys()):
        issues.append(f"{rid}: requirement has no evidence")
    for rid in sorted(by_id.keys() - expected_ids):
        issues.append(f"{rid}: evidence for an unknown requirement")

    for req in extraction.requirements:
        ev = by_id.get(req.id)
        if ev is None:
            continue
        if ev.severity != req.severity:
            issues.append(f"{req.id}: severity changed between extraction and evaluation")

        # 2. independent recomputation
        if req.id.startswith("skill:"):
            problem = _check_skill(req, ev, extraction.candidate)
            if problem:
                issues.append(problem)
        else:
            expected = _expected_status(req, extraction.candidate)
            if expected is not None and expected != ev.status:
                issues.append(f"{req.id}: evaluator said {ev.status.value}, recomputation says {expected.value}")

    # 3. independent re-derivation of the decision
    has_contradictions = bool(extraction.contradiction_flags)
    rederived = _rederive(evidence, has_contradictions)
    if rederived != claimed:
        issues.append(f"decision mismatch: evaluator said {claimed.value}, verifier derived {rederived.value}")

    # 4. hard safety invariants
    hard = [e for e in evidence if e.severity == Severity.HARD]
    if claimed == Decision.ELIGIBLE and (has_contradictions or any(e.status != Tri.PASS for e in hard)):
        issues.append("invariant violated: ELIGIBLE with an unmet, unknown or contradictory mandatory requirement")
    if claimed == Decision.NOT_ELIGIBLE and not any(e.status == Tri.FAIL for e in hard):
        issues.append("invariant violated: NOT_ELIGIBLE without a failed mandatory requirement")

    if issues:
        return VerificationResult(False, Decision.NEEDS_REVIEW, rederived, issues)
    return VerificationResult(True, claimed, rederived, [])