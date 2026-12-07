"""Counterfactual explanations: "what would flip this decision?"

Convention (stage S3 MUST use these requirement ids in EvidenceItem):
  skill:<name>        experience:min      experience:max
  education:min       location            work_authorization
  notice_period       restriction:<text>
"""
from app.core.tri_state import Tri
from app.models.decision import Counterfactual, EvidenceItem, SecurityFlag, Severity


def _s(x, fallback: str) -> str:
    return x if x else fallback


def _action(item: EvidenceItem) -> str:
    req = item.requirement
    unknown = item.status == Tri.UNKNOWN
    exp = _s(item.expected, "the required value")
    obs = _s(item.observed, "not stated")

    if req.startswith("skill:"):
        name = req.split(":", 1)[1]
        return (f"Provide skills information so '{name}' can be verified" if unknown
                else f"Acquire or demonstrate '{name}' (not found in the profile)")
    if req == "experience:min":
        return ("Provide work experience history" if unknown
                else f"Needs {exp} of experience (currently {obs})")
    if req == "experience:max":
        return ("Provide work experience history" if unknown
                else f"Experience ({obs}) exceeds the role's maximum ({exp}); only a change to the "
                     f"job's range or a manual exception would change this")
    if req == "education:min":
        return ("Provide education details" if unknown
                else f"Needs education of {exp} or higher (currently {obs})")
    if req == "location":
        return ("Provide preferred locations and remote preference" if unknown
                else f"Candidate would need to be open to {exp} or to remote work")
    if req == "work_authorization":
        return (f"Provide work authorization information for {exp}" if unknown
                else f"Needs authorization to work in {exp}, or an employer willing to sponsor")
    if req == "notice_period":
        return ("Provide notice period" if unknown
                else f"Notice period must be {exp} or shorter (currently {obs})")
    if req.startswith("restriction:"):
        return f"Review employment restriction: {req.split(':', 1)[1]}"
    return f"Resolve requirement '{req}'"


def build_counterfactuals(
    evidence: list[EvidenceItem],
    security_flags: list[SecurityFlag],
) -> list[Counterfactual]:
    out: list[Counterfactual] = []
    seen: set[tuple[str, str]] = set()

    # HARD items that block ELIGIBLE (fail or unknown). SOFT items never flip a decision.
    for item in evidence:
        if item.severity == Severity.HARD and item.status in (Tri.FAIL, Tri.UNKNOWN):
            cf = Counterfactual(requirement=item.requirement, action=_action(item))
            key = (cf.requirement, cf.action)
            if key not in seen:
                seen.add(key)
                out.append(cf)

    # Contradictions block a clean decision too; injection flags do not.
    for f in security_flags:
        if f.kind == "JD_CONTRADICTION":
            cf = Counterfactual(
                requirement="job_description",
                action=f"Clarify the job description: {f.detail}",
            )
            key = (cf.requirement, cf.action)
            if key not in seen:
                seen.add(key)
                out.append(cf)

    return out