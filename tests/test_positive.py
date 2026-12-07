import pytest

from app.models.decision import Decision
from tests.helpers import evidence_ids, exp, run, status_of


def test_all_mandatory_requirements_met_is_eligible():
    r = run()
    assert r.decision == Decision.ELIGIBLE
    assert r.verifier_agreed is True
    assert r.security_flags == []
    assert r.counterfactuals == []
    assert r.unresolved_information == []
    # only the preferred skill (Docker) is missing
    assert all("(preferred)" in m for m in r.missing_qualifications)
    assert r.confidence.final == pytest.approx(0.80)


def test_preferred_skill_present_raises_confidence():
    r = run(candidate={"skills": ["Python", "FastAPI", "SQL", "Docker"]})
    assert r.decision == Decision.ELIGIBLE
    assert r.missing_qualifications == []
    assert r.confidence.final == pytest.approx(1.0)


def test_skill_aliases_match_directly():
    r = run(
        candidate={"skills": ["py", "K8s"]},
        job={"mandatory_skills": ["Python", "Kubernetes"]},
    )
    assert r.decision == Decision.ELIGIBLE
    assert not any(e.inferred for e in r.evidence)


def test_inferred_skill_passes_but_costs_confidence():
    r = run(
        candidate={"skills": ["PyTorch"]},
        job={"mandatory_skills": ["Deep Learning"]},
    )
    assert r.decision == Decision.ELIGIBLE
    assert any(e.inferred for e in r.evidence)
    assert r.confidence.penalties == pytest.approx(0.10)
    assert r.confidence.final == pytest.approx(0.70)


def test_remote_candidate_satisfies_remote_friendly_job():
    r = run(job={"locations": ["Pune"], "remote_allowed": True})
    assert r.decision == Decision.ELIGIBLE
    assert status_of(r, "location").value == "PASS"


def test_city_aliases_are_normalised():
    r = run(candidate={"preferred_locations": ["Bangalore"]})
    assert r.decision == Decision.ELIGIBLE


def test_sponsorship_offered_makes_foreign_candidate_eligible():
    r = run(
        candidate={"authorized_countries": ["India"], "requires_sponsorship": True},
        job={"work_country": "United States", "sponsorship_available": True},
    )
    assert r.decision == Decision.ELIGIBLE


def test_job_that_does_not_ask_for_authorization_does_not_need_it():
    r = run(
        candidate={"authorized_countries": None, "requires_sponsorship": None},
        job={"work_country": None},
    )
    assert r.decision == Decision.ELIGIBLE
    assert "work_authorization" not in evidence_ids(r)