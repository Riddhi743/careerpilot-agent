"""Shared builders for synthetic test data. All data here is fake.

make_candidate() / make_job() return a profile that is ELIGIBLE by default
(confidence 0.80). Tests override only the fields they care about.
Pass None to simulate "not provided".
"""
from app.core.tri_state import Tri
from app.pipeline.orchestrator import run_pipeline


def exp(months: int, skills=("python",)) -> list[dict]:
    return [{"title": "Backend Developer", "duration_months": months, "skills_used": list(skills)}]


def make_candidate(**overrides) -> dict:
    candidate = {
        "candidate_id": "C-001",
        "full_name": None,
        "skills": ["Python", "FastAPI", "SQL"],
        "work_experience": exp(36),
        "education": [{"level": "BACHELORS"}],
        "preferred_locations": ["Bengaluru"],
        "open_to_remote": True,
        "notice_period_days": 30,
        "authorized_countries": ["India"],
        "requires_sponsorship": False,
        "summary": None,
    }
    candidate.update(overrides)
    return candidate


def make_job(**overrides) -> dict:
    job = {
        "job_id": "J-001",
        "title": "Backend Engineer",
        "mandatory_skills": ["Python", "SQL"],
        "preferred_skills": ["Docker"],
        "min_experience_years": 2,
        "min_education": "BACHELORS",
        "locations": ["Bengaluru"],
        "work_country": "India",
        "max_notice_period_days": 60,
    }
    job.update(overrides)
    return job


def make_request(candidate: dict | None = None, job: dict | None = None) -> dict:
    return {
        "candidate": make_candidate(**(candidate or {})),
        "job": make_job(**(job or {})),
    }


def run_outcome(candidate: dict | None = None, job: dict | None = None):
    return run_pipeline(make_request(candidate, job))


def run(candidate: dict | None = None, job: dict | None = None):
    """Run the pipeline and return the EvaluationResponse (asserts input was valid)."""
    outcome = run_outcome(candidate, job)
    assert outcome.ok, outcome.errors
    return outcome.response


def status_of(response, requirement_id: str) -> Tri:
    for item in response.evidence:
        if item.requirement == requirement_id:
            return item.status
    raise KeyError(f"no evidence for {requirement_id}")


def evidence_ids(response) -> set[str]:
    return {e.requirement for e in response.evidence}