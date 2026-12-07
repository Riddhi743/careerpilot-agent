import pytest

from app.models.decision import Decision
from tests.helpers import run

CONTRADICTIONS = [
    pytest.param({"min_experience_years": 5, "max_experience_years": 2}, id="min>max experience"),
    pytest.param({"remote_allowed": True, "onsite_required": True}, id="remote allowed + onsite required"),
    pytest.param({"work_mode": "REMOTE", "onsite_required": True}, id="REMOTE mode + onsite required"),
    pytest.param({"work_mode": "ONSITE", "remote_allowed": True}, id="ONSITE mode + remote allowed"),
    pytest.param({"restrictions": ["No visa sponsorship"], "sponsorship_available": True}, id="no sponsorship vs sponsorship offered"),
    pytest.param({"restrictions": ["Citizens only"], "sponsorship_available": True}, id="citizens only vs sponsorship"),
    pytest.param({"restrictions": ["No remote work"], "remote_allowed": True}, id="no remote vs remote allowed"),
    pytest.param({"restrictions": ["Freshers only"]}, id="freshers only vs min experience"),
    pytest.param({"restrictions": ["Immediate joiners only"]}, id="immediate joiners vs 60 day notice"),
]


@pytest.mark.parametrize("job_overrides", CONTRADICTIONS)
def test_contradictory_job_needs_review(job_overrides):
    r = run(job=job_overrides)
    assert r.decision == Decision.NEEDS_REVIEW
    assert any(f.kind == "JD_CONTRADICTION" for f in r.security_flags)
    assert r.verifier_agreed is True
    assert any("Clarify the job description" in c.action for c in r.counterfactuals)


def test_contradiction_takes_precedence_over_hard_failure():
    # candidate (36 months) fails both min and max experience, but the job
    # itself is incoherent, so the failure cannot be trusted
    r = run(job={"min_experience_years": 5, "max_experience_years": 2})
    assert r.decision == Decision.NEEDS_REVIEW
    assert any("contradictory" in reason for reason in r.reasons)


def test_senior_title_with_tiny_experience_band_is_flagged():
    r = run(job={"title": "Senior Backend Engineer",
                 "min_experience_years": 0, "max_experience_years": 1})
    assert r.decision == Decision.NEEDS_REVIEW
    assert any("senior" in f.detail.lower() for f in r.security_flags)