"""S3 - Eligibility evaluation.

Checks each Requirement against the candidate and emits tri-state evidence.
Missing data is UNKNOWN, never a silent PASS or FAIL.
The soft score is NOT used here: it can only affect confidence later.
"""
from dataclasses import dataclass
from typing import Optional

from app.core.skills_ontology import CandidateSkills, candidate_skill_set, match_skill
from app.core.tri_state import Tri, all_of
from app.models.candidate import EDU_RANK, CandidateProfile
from app.models.decision import Decision, EvidenceItem, Severity
from app.pipeline.s2_extract import ExtractionResult, Requirement

_EPS = 1e-9

_CITY_ALIASES = {
    "bangalore": "bengaluru", "bombay": "mumbai", "madras": "chennai",
    "calcutta": "kolkata", "gurgaon": "gurugram", "new delhi": "delhi",
}
_COUNTRY_ALIASES = {
    "usa": "united states", "us": "united states", "u.s.": "united states",
    "united states of america": "united states", "america": "united states",
    "uk": "united kingdom", "britain": "united kingdom", "great britain": "united kingdom",
    "uae": "united arab emirates",
}


@dataclass
class EvaluationResult:
    evidence: list[EvidenceItem]
    decision: Decision


def _norm_city(s: str) -> str:
    n = s.casefold().split(",")[0].strip()
    return _CITY_ALIASES.get(n, n)


def _norm_country(s: str) -> str:
    n = s.casefold().strip()
    return _COUNTRY_ALIASES.get(n, n)


def _years(months: float) -> str:
    return f"{round(months / 12, 2):g} years"


def _item(req: Requirement, status: Tri, source_field: str, observed: Optional[str] = None,
          inferred: bool = False, note: Optional[str] = None) -> EvidenceItem:
    return EvidenceItem(
        requirement=req.id, severity=req.severity, status=status,
        source_field=source_field, observed=observed, expected=req.expected,
        inferred=inferred, note=note,
    )


def _eval_skill(req: Requirement, cs: CandidateSkills) -> EvidenceItem:
    m = match_skill(req.params["name"], cs)
    if m.status == Tri.PASS:
        note = f"Inferred from '{m.matched_via}'" if m.inferred else None
        return _item(req, m.status, "candidate.skills", m.matched_via, inferred=m.inferred, note=note)
    if m.status == Tri.FAIL:
        return _item(req, m.status, "candidate.skills", "not found")
    return _item(req, m.status, "candidate.skills", None, note="Candidate skills not provided")


def _eval_exp_min(req: Requirement, months: Optional[float]) -> EvidenceItem:
    if months is None:
        return _item(req, Tri.UNKNOWN, "candidate.work_experience", None,
                     note="Work experience not provided")
    ok = months + _EPS >= req.params["years"] * 12
    return _item(req, Tri.PASS if ok else Tri.FAIL, "candidate.work_experience", _years(months))


def _eval_exp_max(req: Requirement, months: Optional[float]) -> EvidenceItem:
    if months is None:
        return _item(req, Tri.UNKNOWN, "candidate.work_experience", None,
                     note="Work experience not provided")
    ok = months <= req.params["years"] * 12 + _EPS
    return _item(req, Tri.PASS if ok else Tri.FAIL, "candidate.work_experience", _years(months))


def _eval_education(req: Requirement, c: CandidateProfile) -> EvidenceItem:
    if c.education is None:
        return _item(req, Tri.UNKNOWN, "candidate.education", None, note="Education not provided")
    if not c.education:
        return _item(req, Tri.FAIL, "candidate.education", "no education listed")
    best = max(c.education, key=lambda e: EDU_RANK[e.level])
    ok = EDU_RANK[best.level] >= EDU_RANK[req.params["level"]]
    return _item(req, Tri.PASS if ok else Tri.FAIL, "candidate.education", best.level.value)


def _eval_location(req: Requirement, c: CandidateProfile) -> EvidenceItem:
    wanted = {_norm_city(x) for x in req.params["locations"]}
    remote_ok = req.params["remote_ok"]
    prefs = None if c.preferred_locations is None else {_norm_city(x) for x in c.preferred_locations}

    parts = []
    if c.preferred_locations is not None:
        parts.append("preferred: " + (", ".join(c.preferred_locations) or "none"))
    if c.open_to_remote is not None:
        parts.append(f"open_to_remote={c.open_to_remote}")
    observed = "; ".join(parts) or None
    src = "candidate.preferred_locations"

    if prefs is not None and prefs & wanted:
        return _item(req, Tri.PASS, src, observed)
    if remote_ok and c.open_to_remote is True:
        return _item(req, Tri.PASS, src, observed, note="Open to remote and the job allows remote")
    if prefs is None:
        return _item(req, Tri.UNKNOWN, src, observed, note="Preferred locations not provided")
    if remote_ok and c.open_to_remote is None:
        return _item(req, Tri.UNKNOWN, src, observed,
                     note="Location mismatch, but remote preference not stated and the job allows remote")
    return _item(req, Tri.FAIL, src, observed)


def _eval_work_authorization(req: Requirement, c: CandidateProfile) -> EvidenceItem:
    country = _norm_country(req.params["country"])
    job_sponsors: Optional[bool] = req.params["sponsorship"]
    auth = None if c.authorized_countries is None else {_norm_country(x) for x in c.authorized_countries}
    rs = c.requires_sponsorship
    in_auth = auth is not None and country in auth

    parts = []
    if c.authorized_countries is not None:
        parts.append("authorized: " + (", ".join(c.authorized_countries) or "none"))
    if rs is not None:
        parts.append(f"requires_sponsorship={rs}")
    observed = "; ".join(parts) or None
    src = "candidate.authorized_countries"

    # conflicting candidate data -> never guess
    if rs is True and in_auth:
        return _item(req, Tri.UNKNOWN, src, observed,
                     note="Conflicting: needs sponsorship but is also authorized in this country")
    if rs is False and auth is not None and not in_auth:
        return _item(req, Tri.UNKNOWN, src, observed,
                     note="Conflicting: needs no sponsorship but is not authorized in this country")

    if in_auth:
        return _item(req, Tri.PASS, src, observed)

    if rs is True or auth is not None:   # here the candidate is NOT authorized in the country
        if job_sponsors is True:
            return _item(req, Tri.PASS, src, observed, note="Needs sponsorship; the employer offers it")
        if job_sponsors is False:
            return _item(req, Tri.FAIL, src, observed, note="Needs sponsorship; the job offers none")
        return _item(req, Tri.UNKNOWN, src, observed,
                     note="Needs sponsorship; the job does not say whether it is offered")

    return _item(req, Tri.UNKNOWN, src, None, note="Work authorization not provided")


def _eval_notice(req: Requirement, c: CandidateProfile) -> EvidenceItem:
    if c.notice_period_days is None:
        return _item(req, Tri.UNKNOWN, "candidate.notice_period_days", None,
                     note="Notice period not provided")
    ok = c.notice_period_days <= req.params["days"]
    return _item(req, Tri.PASS if ok else Tri.FAIL, "candidate.notice_period_days",
                 f"{c.notice_period_days} days")


def _evaluate_one(req: Requirement, c: CandidateProfile, cs: CandidateSkills,
                  months: Optional[float]) -> EvidenceItem:
    rid = req.id
    if rid.startswith("skill:"):
        return _eval_skill(req, cs)
    if rid == "experience:min":
        return _eval_exp_min(req, months)
    if rid == "experience:max":
        return _eval_exp_max(req, months)
    if rid == "education:min":
        return _eval_education(req, c)
    if rid == "location":
        return _eval_location(req, c)
    if rid == "work_authorization":
        return _eval_work_authorization(req, c)
    if rid == "notice_period":
        return _eval_notice(req, c)
    if rid.startswith("restriction:"):
        return _item(req, Tri.UNKNOWN, "job.restrictions", None,
                     note="Restriction cannot be verified automatically; needs human review")
    raise ValueError(f"Unknown requirement id: {rid}")


def derive_decision(evidence: list[EvidenceItem], has_contradictions: bool) -> Decision:
    """Precedence: contradiction > hard FAIL > hard UNKNOWN > ELIGIBLE.
    Soft items never appear here, so no score can override a mandatory rule."""
    if has_contradictions:
        return Decision.NEEDS_REVIEW
    hard = [i for i in evidence if i.severity == Severity.HARD]
    if not hard:
        return Decision.NEEDS_REVIEW   # nothing mandatory to verify against
    combined = all_of(i.status for i in hard)
    if combined == Tri.FAIL:
        return Decision.NOT_ELIGIBLE
    if combined == Tri.UNKNOWN:
        return Decision.NEEDS_REVIEW
    return Decision.ELIGIBLE


def evaluate(extraction: ExtractionResult) -> EvaluationResult:
    c = extraction.candidate
    cs = candidate_skill_set(c)
    months = None if c.work_experience is None else float(sum(e.duration_months for e in c.work_experience))
    evidence = [_evaluate_one(r, c, cs, months) for r in extraction.requirements]
    decision = derive_decision(evidence, has_contradictions=bool(extraction.contradiction_flags))
    return EvaluationResult(evidence=evidence, decision=decision)