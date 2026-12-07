from app.core.tri_state import Tri
from app.models.decision import Decision
from app.pipeline.s1_validate import validate_input
from app.pipeline.s2_extract import extract
from app.pipeline.s3_evaluate import evaluate
from app.pipeline.s4_verify import verify
from tests.helpers import exp, make_request


def _prepare(candidate=None, job=None):
    v = validate_input(make_request(candidate, job))
    assert v.ok
    x = extract(v.request)
    return x, evaluate(x)


def test_verifier_agrees_with_an_honest_evaluation():
    x, ev = _prepare()
    result = verify(x, ev.evidence, ev.decision)
    assert result.agreed
    assert result.final_decision == Decision.ELIGIBLE


def test_forged_eligible_claim_is_downgraded():
    x, ev = _prepare(candidate={"work_experience": exp(6)})
    assert ev.decision == Decision.NOT_ELIGIBLE
    result = verify(x, ev.evidence, Decision.ELIGIBLE)
    assert not result.agreed
    assert result.final_decision == Decision.NEEDS_REVIEW
    assert any("invariant" in i for i in result.issues)


def test_tampered_evidence_is_caught_by_recomputation():
    x, ev = _prepare(candidate={"work_experience": exp(6)})
    tampered = [
        e.model_copy(update={"status": Tri.PASS}) if e.requirement == "experience:min" else e
        for e in ev.evidence
    ]
    result = verify(x, tampered, Decision.ELIGIBLE)   # consistent with the tampered evidence
    assert not result.agreed
    assert result.final_decision == Decision.NEEDS_REVIEW
    assert any("recomputation" in i for i in result.issues)


def test_missing_evidence_is_caught():
    x, ev = _prepare()
    trimmed = [e for e in ev.evidence if e.requirement != "notice_period"]
    result = verify(x, trimmed, Decision.ELIGIBLE)
    assert not result.agreed
    assert any("no evidence" in i for i in result.issues)


def test_tampered_location_evidence_is_caught():
    x, ev = _prepare(candidate={"preferred_locations": ["Mumbai"], "open_to_remote": False})
    assert ev.decision == Decision.NOT_ELIGIBLE
    tampered = [e.model_copy(update={"status": Tri.PASS}) if e.requirement == "location" else e
                for e in ev.evidence]
    result = verify(x, tampered, Decision.ELIGIBLE)
    assert not result.agreed
    assert any(i.startswith("location") and "recomputation" in i for i in result.issues)


def test_tampered_work_authorization_evidence_is_caught():
    x, ev = _prepare(
        candidate={"authorized_countries": ["India"], "requires_sponsorship": True},
        job={"work_country": "United States", "sponsorship_available": False},
    )
    assert ev.decision == Decision.NOT_ELIGIBLE
    tampered = [e.model_copy(update={"status": Tri.PASS}) if e.requirement == "work_authorization" else e
                for e in ev.evidence]
    result = verify(x, tampered, Decision.ELIGIBLE)
    assert not result.agreed
    assert any(i.startswith("work_authorization") and "recomputation" in i for i in result.issues)