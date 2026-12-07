# CareerPilot Job Eligibility Agent

A standalone, explainable job-eligibility agent. It evaluates synthetic candidate profiles against synthetic job descriptions and returns **ELIGIBLE**, **NOT_ELIGIBLE** or **NEEDS_REVIEW**, with reasons, missing qualifications, unresolved information, counterfactuals and a documented confidence score.

- Python + FastAPI, **no LLM, no paid services, no external calls**
- Synthetic data only; nothing is stored
- 118 automated tests (positive, negative, boundary, adversarial, property-based)

## What makes it different

| Feature | What it does |
|---|---|
| Three-valued logic | Every requirement is PASS, FAIL or UNKNOWN. Missing data is never silently treated as a pass or a fail. |
| Independent verifier | Stage 4 recomputes experience, notice period, education, location, work authorization and skills from the raw candidate, re-derives the decision with separate logic, and enforces safety invariants. It can only downgrade to NEEDS_REVIEW, never upgrade. |
| Counterfactuals | Each blocking requirement comes with the smallest change that would resolve it, for example "Provide work authorization information for India". |
| Injection quarantine | Instruction-like text in free-text fields is removed before evaluation, reported in `security_flags`, and has no effect on the decision. Handles zero-width characters, lookalike letters, leetspeak and spaced letters. |
| Contradiction detection | Contradictory job descriptions (for example min experience above max) produce NEEDS_REVIEW with the exact conflicting fields. |
| Stage trace | Every response lists what each of the five stages did and whether it flagged or downgraded anything. |
| Property-based tests | Hypothesis checks the core invariants across hundreds of random inputs. |

## Installation

Requires Python 3.10+.

```bash
git clone https://github.com/Riddhi743/careerpilot-agent.git
cd careerpilot-agent
python -m venv .venv

# Windows PowerShell
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

## Run

```bash
uvicorn app.main:app --reload
```

- Interactive docs (Swagger UI): http://127.0.0.1:8000/docs
- OpenAPI schema: http://127.0.0.1:8000/openapi.json

## Run the tests

```bash
pytest          # 118 tests
pytest -v       # verbose, one line per test
```

The saved execution output is in `docs/test_results.txt`.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness check |
| GET | `/v1/rules` | Decision precedence, confidence method and limits |
| POST | `/v1/evaluate` | Evaluate one candidate against one job |
| POST | `/v1/evaluate/batch` | Evaluate one candidate against up to 20 jobs, ranked ELIGIBLE, NEEDS_REVIEW, NOT_ELIGIBLE |

Status codes: `200` success, `413` body too large, `422` validation error, `500` generic internal error.

Example (macOS / Linux; on Windows PowerShell use `curl.exe` and a JSON file, or just use `/docs`):

```bash
curl -X POST http://127.0.0.1:8000/v1/evaluate \
  -H "Content-Type: application/json" \
  -d @docs/example_request.json
```

More requests and responses are in [`docs/sample_requests.md`](docs/sample_requests.md).

### Candidate fields

`candidate_id` (required), `full_name`, `skills`, `work_experience[]` (`title`, `duration_months`, `skills_used`), `education[]` (`level`), `preferred_locations`, `open_to_remote`, `notice_period_days`, `authorized_countries`, `requires_sponsorship`, `summary`.

`null` means "not provided" (leads to UNKNOWN). An empty list means "provided, and there is nothing" (leads to FAIL). The two are deliberately different.

### Job fields

`job_id`, `title` (required), `mandatory_skills`, `preferred_skills`, `min_experience_years`, `max_experience_years`, `locations`, `work_mode`, `remote_allowed`, `onsite_required`, `min_education`, `work_country`, `sponsorship_available`, `max_notice_period_days`, `restrictions`, `description`.

## Architecture

```mermaid
flowchart LR
    A[POST /v1/evaluate] --> B[S1 Validate]
    B --> C[S2 Sanitize + Extract]
    C --> D[S3 Evaluate]
    D --> E[S4 Verify]
    E --> F[S5 Respond + Redact]
    C -. injection text removed, flagged .-> F
    C -. JD contradiction .-> D
    E -- disagreement --> G[Force NEEDS_REVIEW]
    G --> F
```

| Stage | File | Responsibility |
|---|---|---|
| S1 Validate | `pipeline/s1_validate.py` | Schema, size and type checks. Errors never echo the input. |
| S2 Extract | `pipeline/s2_extract.py` | Quarantine injection text, detect JD contradictions, build the list of HARD and SOFT requirements. |
| S3 Evaluate | `pipeline/s3_evaluate.py` | Check each requirement and emit PASS, FAIL or UNKNOWN evidence. |
| S4 Verify | `pipeline/s4_verify.py` | Independent recomputation and decision re-derivation. |
| S5 Respond | `pipeline/s5_respond.py` | Reasons, confidence, counterfactuals, stage trace, then redaction of sensitive data. |

## Decision rules

Evaluated in this order:

1. The job description is contradictory: **NEEDS_REVIEW**
2. Any mandatory (HARD) requirement is FAIL: **NOT_ELIGIBLE**
3. Any mandatory requirement is UNKNOWN: **NEEDS_REVIEW**
4. All mandatory requirements are PASS: **ELIGIBLE**
5. The verifier disagrees with the evaluator at any point: **NEEDS_REVIEW**

Preferred (SOFT) skills never enter this table. They only affect confidence, so a high matching score can never override a mandatory restriction.

A contradictory job description is checked first because a FAIL caused by an incoherent requirement cannot be trusted.

## Confidence calculation

```
coverage   = weight of known requirements / weight of all requirements   (HARD = 3, SOFT = 1)
soft_score = weight of passed preferred requirements / weight of all preferred ones (1.0 if none)
penalties  = 0.05 if prompt injection was detected
           + 0.10 if any passed requirement relied on an inferred skill match

ELIGIBLE      = coverage * (0.80 + 0.20 * soft_score) - penalties
NOT_ELIGIBLE  = 0.90 + 0.10 * coverage        (a verified hard failure is decisive)
NEEDS_REVIEW  = min(coverage, 0.60) - penalties
```

All values are clamped to [0, 1]. Confidence describes a decision; it never changes one. The full breakdown (`coverage`, `soft_score`, `penalties`, `final`, `method`) is in every response.

## Security and reliability

| Threat | Handling |
|---|---|
| Malformed or oversized input | Strict Pydantic schemas, `extra="forbid"`, list and string length limits, 200 KB body limit. Errors never echo input values. |
| Missing information | Tri-state logic. Unknown mandatory data gives NEEDS_REVIEW and lists exactly what is missing. |
| Conflicting requirements | Dedicated detector, 9+ rule types, produces NEEDS_REVIEW with the conflicting fields. |
| Prompt injection | Detected after unicode normalisation and removed per sentence. Reported in `security_flags`. Free text is never interpreted by the decision logic, which limits the impact of prompt injection. A property test checks that injected text never changes the decision. |
| Forged decisions | Unknown fields such as `decision` are rejected. The verifier downgrades any inconsistent evaluation. |
| Sensitive data disclosure | Emails, phone numbers, national IDs, PAN, SSN, card numbers and API-key patterns are redacted from every response. Logs contain only a hashed candidate id and exception types, never messages. Responses carry `Cache-Control: no-store`. |
| Cross-user data access | Not applicable by design: **no persistence is implemented**, so no data is stored between requests. |

## Technical decisions

- **Deterministic rules, no LLM.** The brief requires the system to work without paid APIs, and rule-based decisions are reproducible, testable and do not depend on interpreting free text.
- **Requirements as data.** S2 turns a job into `Requirement` objects and S3 only evaluates them. That is what lets S4 verify independently.
- **UNKNOWN is a first-class value.** This is the cleanest way to meet the "missing information" requirement without guessing.
- **Contradiction beats hard failure.** An incoherent job description makes any FAIL untrustworthy.
- **Offline skill ontology.** Aliases (`k8s` = `kubernetes`) pass directly. Implications (`PyTorch` implies `deep learning`) pass but are marked `inferred` and cost confidence. Matching is by canonical name, never substring, so `java` does not match `javascript`.
- **Restrictions are enforced where they can be verified.** Five types map onto checkable fields (no sponsorship, citizens only, no remote, remote only, immediate joiners). Anything else goes to human review.

## Known limitations

- Experience is the total of all roles, not experience relevant to the required skills, and overlapping roles are double counted.
- Education is matched by level only; field of study is accepted but not evaluated.
- The skill ontology is small and hand-written. Unlisted synonyms count as different skills.
- Location matching is by city name with a few aliases. There is no geographic reasoning (for example, nearby cities).
- Injection detection is pattern-based and English-centric. A novel phrasing could be missed. Free text never influences the decision logic, which limits the damage.
- Free-text restrictions are classified with regular expressions. Five types are enforced (no sponsorship, citizens only, no remote, remote only, immediate joiners). Anything else goes to NEEDS_REVIEW instead of being guessed.
- Work authorization is modelled at country level only (no visa types or dates).
- Redaction is pattern-based and can miss unusual formats. Names are not redacted from free text.
- The 413 limit relies on the `Content-Length` header. A production deployment should also enforce it in a reverse proxy.
- The verifier shares the requirement list and the skill-matching code with S3; it independently recomputes the other checks and the final decision.
- "Agentic" here means a modular, deterministic multi-stage pipeline. No LLM or planning loop is used, since the brief makes an LLM optional.
- Confidence is a documented heuristic, not a calibrated probability.
- No authentication or rate limiting, because the service stores nothing and is a standalone assessment.

## AI tools used

See [`docs/ai_disclosure.md`](docs/ai_disclosure.md).

## Project structure

```
app/
  main.py                 FastAPI routes
  config.py               weights, thresholds, limits
  models/                 candidate, job, decision, api schemas
  pipeline/               s1_validate ... s5_respond, orchestrator
  core/                   tri_state, injection_guard, contradictions, geo,
                          skills_ontology, confidence, counterfactuals
  security/redaction.py
tests/                    118 tests
docs/                     sample_requests.md, ai_disclosure.md,
                          example_request.json, test_results.txt
```