# Architecture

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

## Data flow

1. **S1 Validate**: strict schema, size and type checks. Rejects unknown fields. Errors never echo input.
2. **S2 Sanitize + Extract**: removes injection text from every string, detects contradictory job descriptions, and turns the job into a list of HARD and SOFT `Requirement` objects.
3. **S3 Evaluate**: checks each requirement and emits `EvidenceItem` records with status PASS, FAIL or UNKNOWN, then derives a decision.
4. **S4 Verify**: ignores S3's logic. Recomputes experience, notice period, education and skills from the raw candidate, re-derives the decision with a separate implementation, and enforces invariants. It can only downgrade to NEEDS_REVIEW.
5. **S5 Respond**: builds reasons, missing qualifications, unresolved information, counterfactuals and confidence, then redacts sensitive data.

## Invariants (enforced by tests, including property-based tests)

- A failed mandatory requirement never yields ELIGIBLE.
- An unknown mandatory requirement never yields ELIGIBLE.
- A contradictory job description always yields NEEDS_REVIEW.
- Preferred skills never change the decision, only confidence.
- Text injected into free-text fields never changes the decision.
- Confidence is always within [0, 1], and the verifier always agrees on honest evaluations.

## Module map

| Module | Role |
|---|---|
| `core/tri_state.py` | PASS / FAIL / UNKNOWN logic |
| `core/injection_guard.py` | Normalisation, detection and quarantine of instruction-like text |
| `core/contradictions.py` | Job description conflict rules |
| `core/skills_ontology.py` | Offline aliases and implications |
| `core/confidence.py` | Documented confidence formula |
| `core/counterfactuals.py` | "What would flip this decision" |
| `security/redaction.py` | PII and secret redaction, log-safe hashing |

## Persistence

None, by design. The service is stateless, so no cross-user data access is possible.