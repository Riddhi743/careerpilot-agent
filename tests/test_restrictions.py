import pytest

from app.models.decision import Decision
from tests.helpers import evidence_ids, run

E, N = Decision.ELIGIBLE, Decision.NOT_ELIGIBLE
IMMEDIATE = {"restrictions": ["Immediate joiners only"], "max_notice_period_days": None}


def test_immediate_joiner_with_short_notice_is_eligible():
    assert run(candidate={"notice_period_days": 10}, job=IMMEDIATE).decision == E


def test_immediate_joiner_with_long_notice_is_not_eligible():
    r = run(candidate={"notice_period_days": 30}, job=IMMEDIATE)
    assert r.decision == N
    assert any(c.requirement == "notice_period" for c in r.counterfactuals)


@pytest.mark.parametrize("days,expected", [(15, E), (16, N)])
def test_immediate_joiner_notice_boundary(days, expected):
    assert run(candidate={"notice_period_days": days}, job=IMMEDIATE).decision == expected


def test_immediate_joiner_with_missing_notice_needs_review():
    assert run(candidate={"notice_period_days": None}, job=IMMEDIATE).decision == Decision.NEEDS_REVIEW


def test_job_notice_limit_tighter_than_immediate_cap_still_applies():
    job = {"restrictions": ["Immediate joiners only"], "max_notice_period_days": 10}
    assert run(candidate={"notice_period_days": 12}, job=job).decision == N


def test_immediate_joiner_is_enforced_not_left_unverifiable():
    ids = evidence_ids(run(candidate={"notice_period_days": 10}, job=IMMEDIATE))
    assert "notice_period" in ids
    assert not any(i.startswith("restriction:") for i in ids)