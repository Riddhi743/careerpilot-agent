import copy
from app.pipeline.orchestrator import run_pipeline
from app.pipeline.s1_validate import validate_input
from app.pipeline.s2_extract import extract
from app.pipeline.s3_evaluate import evaluate
from app.pipeline.s4_verify import verify
from app.models.decision import Decision

BASE = {
    "candidate": {
        "candidate_id": "C1", "skills": ["Python", "FastAPI"],
        "work_experience": [{"title": "Backend Dev", "duration_months": 30, "skills_used": ["python"]}],
        "education": [{"level": "BACHELORS"}], "preferred_locations": ["Bengaluru"],
        "notice_period_days": 30, "authorized_countries": ["India"],
    },
    "job": {
        "job_id": "J1", "title": "Backend Engineer",
        "mandatory_skills": ["Python", "REST API"], "preferred_skills": ["Docker"],
        "min_experience_years": 2, "min_education": "BACHELORS",
        "locations": ["Bangalore"], "work_country": "India", "max_notice_period_days": 60,
    },
}

# A: all mandatory requirements met
a = run_pipeline(BASE).response
print("A:", a.decision.value, a.confidence.final, a.verifier_agreed)
for r in a.reasons: print("   -", r)

# B: contradictory job description
b_raw = copy.deepcopy(BASE)
b_raw["job"].update(min_experience_years=5, max_experience_years=2)
b = run_pipeline(b_raw).response
print("B:", b.decision.value, b.confidence.final, [c.action for c in b.counterfactuals])

# C: forge an ELIGIBLE claim on a candidate who fails a mandatory requirement
c_raw = copy.deepcopy(BASE)
c_raw["job"]["min_experience_years"] = 5
x = extract(validate_input(c_raw).request)
ev = evaluate(x).evidence
v = verify(x, ev, Decision.ELIGIBLE)
print("C:", v.agreed, v.final_decision.value)
for i in v.issues: print("   -", i)

# D: malformed input
print("D:", run_pipeline({"candidate": 5, "job": []}).errors)