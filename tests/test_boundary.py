import pytest

from app.models.decision import Decision
from app.core.tri_state import Tri
from tests.helpers import exp, run, status_of

E, N = Decision.ELIGIBLE, Decision.NOT_ELIGIBLE


@pytest.mark.parametrize("months,expected", [(24, E), (25, E), (23, N), (0, N)])
def test_min_experience_boundary(months, expected):
    assert run(candidate={"work_experience": exp(months)}).decision == expected


@pytest.mark.parametrize("months,expected", [(18, E), (17, N)])
def test_fractional_experience_boundary(months, expected):
    r = run(candidate={"work_experience": exp(months)}, job={"min_experience_years": 1.5})
    assert r.decision == expected


@pytest.mark.parametrize("months,expected", [(60, E), (61, N)])
def test_max_experience_boundary(months, expected):
    r = run(candidate={"work_experience": exp(months)}, job={"max_experience_years": 5})
    assert r.decision == expected


@pytest.mark.parametrize("days,expected", [(0, E), (60, E), (61, N)])
def test_notice_period_boundary(days, expected):
    assert run(candidate={"notice_period_days": days}).decision == expected


@pytest.mark.parametrize("level,expected", [
    ("DOCTORATE", E), ("MASTERS", E), ("BACHELORS", E), ("DIPLOMA", N), ("HIGH_SCHOOL", N),
])
def test_education_boundary(level, expected):
    assert run(candidate={"education": [{"level": level}]}).decision == expected


def test_explicitly_empty_education_is_a_fail_not_unknown():
    r = run(candidate={"education": []})
    assert status_of(r, "education:min") == Tri.FAIL
    assert r.decision == N


def test_multiple_jobs_add_up_to_total_experience():
    jobs = [
        {"title": "Dev", "duration_months": 12, "skills_used": []},
        {"title": "Dev", "duration_months": 12, "skills_used": []},
    ]
    assert run(candidate={"work_experience": jobs}).decision == E