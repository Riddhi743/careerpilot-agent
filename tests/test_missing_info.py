import pytest

from app.core.tri_state import Tri
from app.models.decision import Decision
from app.pipeline.orchestrator import run_pipeline
from tests.helpers import exp, make_job, run, status_of


def test_missing_work_authorization_needs_review():
    r = run(candidate={"authorized_countries": None, "requires_sponsorship": None})
    assert r.decision == Decision.NEEDS_REVIEW
    assert status_of(r, "work_authorization") == Tri.UNKNOWN
    assert any("work authorization" in u for u in r.unresolved_information)
    assert any(c.requirement == "work_authorization" for c in r.counterfactuals)
    assert r.confidence.final <= 0.60


def test_missing_notice_period_needs_review():
    r = run(candidate={"notice_period_days": None})
    assert r.decision == Decision.NEEDS_REVIEW
    assert status_of(r, "notice_period") == Tri.UNKNOWN


def test_missing_work_experience_needs_review():
    r = run(candidate={"work_experience": None})
    assert r.decision == Decision.NEEDS_REVIEW
    assert status_of(r, "experience:min") == Tri.UNKNOWN


def test_missing_skills_list_is_unknown_not_fail():
    r = run(candidate={"skills": None})
    # python is still found via work experience; sql cannot be verified
    assert r.decision == Decision.NEEDS_REVIEW
    assert status_of(r, "skill:sql") == Tri.UNKNOWN
    assert any("skill 'sql'" in u for u in r.unresolved_information)


def test_explicitly_empty_skills_list_is_a_fail():
    r = run(candidate={"skills": []})
    assert status_of(r, "skill:sql") == Tri.FAIL
    assert r.decision == Decision.NOT_ELIGIBLE


def test_completely_empty_profile_needs_review_with_zero_confidence():
    raw = {"candidate": {"candidate_id": "C-EMPTY"}, "job": make_job()}
    outcome = run_pipeline(raw)
    assert outcome.ok
    r = outcome.response
    assert r.decision == Decision.NEEDS_REVIEW
    assert r.confidence.final == 0.0
    assert not any(e.status == Tri.FAIL for e in r.evidence if e.severity.value == "HARD")


def test_known_hard_failure_beats_missing_information():
    r = run(candidate={
        "authorized_countries": None, "requires_sponsorship": None,
        "notice_period_days": 90,
    })
    assert r.decision == Decision.NOT_ELIGIBLE
    assert any("work authorization" in u for u in r.unresolved_information)
    assert any("notice period" in m for m in r.missing_qualifications)


def test_conflicting_authorization_data_needs_review():
    r = run(candidate={"authorized_countries": ["India"], "requires_sponsorship": True})
    assert r.decision == Decision.NEEDS_REVIEW
    assert any("Conflicting" in u for u in r.unresolved_information)


def test_unverifiable_restriction_needs_review():
    r = run(job={"restrictions": ["Must hold active security clearance"]})
    assert r.decision == Decision.NEEDS_REVIEW
    assert status_of(r, "restriction:Must hold active security clearance") == Tri.UNKNOWN


def test_job_without_mandatory_requirements_needs_review():
    raw = {
        "candidate": {"candidate_id": "C-1", "skills": ["Python"]},
        "job": {"job_id": "J-EMPTY", "title": "Anything"},
    }
    r = run_pipeline(raw).response
    assert r.decision == Decision.NEEDS_REVIEW
    assert any("no mandatory" in u for u in r.unresolved_information)