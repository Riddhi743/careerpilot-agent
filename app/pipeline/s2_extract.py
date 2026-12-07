"""S2 - Sanitize + requirement extraction.

1. Quarantine prompt-injection text in candidate and job.
2. Detect contradictory job descriptions.
3. Turn the job into a flat list of Requirements (HARD or SOFT).

Requirement ids follow the convention counterfactuals.py relies on:
  skill:<canonical>  experience:min  experience:max  education:min
  location  work_authorization  notice_period  restriction:<text>
"""
from dataclasses import dataclass, field
from typing import Any, Optional

from app import config
from app.core.contradictions import (
    _CITIZEN_ONLY, _IMMEDIATE, _NO_REMOTE, _NO_SPONSOR, _REMOTE_ONLY, detect_contradictions,
)
from app.core.injection_guard import sanitize_model
from app.core.skills_ontology import canonical
from app.models.candidate import CandidateProfile
from app.models.decision import EvaluateRequest, SecurityFlag, Severity
from app.models.job import JobDescription, WorkMode


@dataclass(frozen=True)
class Requirement:
    id: str
    severity: Severity
    expected: Optional[str] = None
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    candidate: CandidateProfile
    job: JobDescription
    requirements: list[Requirement]
    injection_flags: list[SecurityFlag]
    contradiction_flags: list[SecurityFlag]
    warnings: list[str]

    @property
    def security_flags(self) -> list[SecurityFlag]:
        return self.injection_flags + self.contradiction_flags


def _classify_restriction(text_cf: str) -> str:
    """Map free-text restrictions onto fields we can actually verify."""
    if _NO_SPONSOR.search(text_cf) or _CITIZEN_ONLY.search(text_cf):
        return "no_sponsorship"
    if _NO_REMOTE.search(text_cf):
        return "no_remote"
    if _REMOTE_ONLY.search(text_cf):
        return "remote_only"
    if _IMMEDIATE.search(text_cf):
        return "immediate"
    return "other"


def _build_requirements(job: JobDescription) -> tuple[list[Requirement], list[str]]:
    reqs: list[Requirement] = []
    warnings: list[str] = []

    classified = [(r, _classify_restriction(r.casefold())) for r in job.restrictions]
    kinds = {k for _, k in classified}

    # Effective job traits: structured fields combined with restriction text
    sponsorship = False if "no_sponsorship" in kinds else job.sponsorship_available
    fully_remote = job.work_mode == WorkMode.REMOTE or "remote_only" in kinds
    remote_ok = (
        (job.remote_allowed is True or fully_remote)
        and "no_remote" not in kinds
        and job.onsite_required is not True
        and job.work_mode != WorkMode.ONSITE
    )

    # Skills (mandatory first, so a skill listed in both stays HARD)
    seen: set[str] = set()
    for severity, names in ((Severity.HARD, job.mandatory_skills), (Severity.SOFT, job.preferred_skills)):
        for name in names:
            canon = canonical(name)
            if canon in seen:
                continue
            seen.add(canon)
            reqs.append(Requirement(f"skill:{canon}", severity, expected=canon, params={"name": canon}))

    if job.min_experience_years is not None:
        y = job.min_experience_years
        reqs.append(Requirement("experience:min", Severity.HARD, f"{y:g} years", {"years": y}))
    if job.max_experience_years is not None:
        y = job.max_experience_years
        reqs.append(Requirement("experience:max", Severity.HARD, f"{y:g} years", {"years": y}))
    if job.min_education is not None:
        reqs.append(Requirement("education:min", Severity.HARD, job.min_education.value,
                                {"level": job.min_education}))

    if job.locations and not fully_remote:
        reqs.append(Requirement("location", Severity.HARD, ", ".join(job.locations),
                                {"locations": list(job.locations), "remote_ok": remote_ok}))
    elif not job.locations and job.work_mode in (WorkMode.ONSITE, WorkMode.HYBRID):
        warnings.append("Onsite/hybrid role does not list a location, so location was not checked")

    if job.work_country:
        reqs.append(Requirement("work_authorization", Severity.HARD, job.work_country,
                                {"country": job.work_country, "sponsorship": sponsorship}))

    # Notice period: the job's own limit, tightened by an "immediate joiners" restriction
    notice_limit = job.max_notice_period_days
    if "immediate" in kinds:
        cap = config.IMMEDIATE_JOINER_MAX_DAYS
        notice_limit = cap if notice_limit is None else min(notice_limit, cap)
    if notice_limit is not None:
        reqs.append(Requirement("notice_period", Severity.HARD, f"{notice_limit} days",
                                {"days": notice_limit}))

    # Restrictions we cannot verify automatically -> human review
    seen_r: set[str] = set()
    for text, kind in classified:
        if kind == "other" and text.casefold() not in seen_r:
            seen_r.add(text.casefold())
            reqs.append(Requirement(f"restriction:{text}", Severity.HARD, text))

    if not any(r.severity == Severity.HARD for r in reqs):
        warnings.append("Job defines no mandatory requirements")

    return reqs, warnings


def extract(request: EvaluateRequest) -> ExtractionResult:
    candidate, c_flags = sanitize_model(request.candidate, "candidate")
    job, j_flags = sanitize_model(request.job, "job")
    contradictions = detect_contradictions(job)
    requirements, warnings = _build_requirements(job)
    return ExtractionResult(
        candidate=candidate,
        job=job,
        requirements=requirements,
        injection_flags=c_flags + j_flags,
        contradiction_flags=contradictions,
        warnings=warnings,
    )