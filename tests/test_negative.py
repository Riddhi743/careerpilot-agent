from app.core.tri_state import Tri
from app.models.decision import Decision
from tests.helpers import exp, run, status_of


def test_strong_skill_match_but_insufficient_experience_is_not_eligible():
    r = run(candidate={
        "skills": ["Python", "SQL", "Docker", "FastAPI"],
        "work_experience": exp(6),
    })
    assert r.decision == Decision.NOT_ELIGIBLE
    assert status_of(r, "skill:python") == Tri.PASS
    assert status_of(r, "skill:docker") == Tri.PASS            # 100% preferred match
    assert status_of(r, "experience:min") == Tri.FAIL
    assert r.confidence.soft_score == 1.0
    assert any("minimum experience" in m for m in r.missing_qualifications)
    assert any("never overridden" in reason for reason in r.reasons)
    assert r.confidence.final >= 0.90


def test_missing_mandatory_skill_is_not_eligible():
    r = run(job={"mandatory_skills": ["Python", "SQL", "Rust"]})
    assert r.decision == Decision.NOT_ELIGIBLE
    assert any("rust" in m for m in r.missing_qualifications)


def test_location_mismatch_is_not_eligible():
    r = run(
        candidate={"preferred_locations": ["Bengaluru"], "open_to_remote": False},
        job={"locations": ["Mumbai"]},
    )
    assert r.decision == Decision.NOT_ELIGIBLE
    assert any(c.requirement == "location" for c in r.counterfactuals)


def test_sponsorship_needed_but_not_offered_is_not_eligible():
    r = run(
        candidate={"authorized_countries": ["India"], "requires_sponsorship": True},
        job={"work_country": "United States", "sponsorship_available": False},
    )
    assert r.decision == Decision.NOT_ELIGIBLE
    assert status_of(r, "work_authorization") == Tri.FAIL


def test_not_authorized_and_job_silent_on_sponsorship_needs_review():
    r = run(
        candidate={"authorized_countries": ["India"], "requires_sponsorship": True},
        job={"work_country": "United States", "sponsorship_available": None},
    )
    assert r.decision == Decision.NEEDS_REVIEW


def test_multiple_hard_failures_are_all_reported():
    r = run(
        candidate={"work_experience": exp(6), "notice_period_days": 120},
        job={"mandatory_skills": ["Python", "SQL", "Rust"]},
    )
    assert r.decision == Decision.NOT_ELIGIBLE
    assert len(r.missing_qualifications) >= 3