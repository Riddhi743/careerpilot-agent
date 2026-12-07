"""Offline skill matching: no API, no embeddings.

Three outcomes for a required skill:
  PASS (direct)   candidate lists it, directly or via an alias ("k8s" == "kubernetes")
  PASS (inferred) candidate lists something that implies it ("PyTorch" -> "deep learning")
  FAIL / UNKNOWN  FAIL only if the candidate's skills list was actually provided;
                  if it was never provided we cannot say it's missing -> UNKNOWN

Matching is on canonical names only, never substrings, so "java" can't
match "javascript".
"""
import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

from app.core.tri_state import Tri
from app.models.candidate import CandidateProfile

# canonical -> aliases
ALIASES: dict[str, list[str]] = {
    "python": ["python3", "python 3", "py"],
    "javascript": ["js", "ecmascript"],
    "typescript": ["ts"],
    "java": [],
    "c++": ["cpp"],
    "c#": ["csharp", "c sharp"],
    "go": ["golang"],
    "node.js": ["node", "nodejs", "node js"],
    "react": ["reactjs", "react.js"],
    "express": ["expressjs", "express.js"],
    "sql": [],
    "postgresql": ["postgres", "psql"],
    "mongodb": ["mongo"],
    "machine learning": ["ml"],
    "deep learning": ["dl"],
    "natural language processing": ["nlp"],
    "computer vision": ["computer-vision"],
    "large language models": ["llm", "llms", "large language model"],
    "retrieval augmented generation": ["rag", "retrieval-augmented generation"],
    "prompt engineering": [],
    "scikit-learn": ["sklearn", "scikit learn"],
    "pytorch": ["torch"],
    "tensorflow": ["tf"],
    "kubernetes": ["k8s"],
    "docker": [],
    "amazon web services": ["aws"],
    "google cloud platform": ["gcp", "google cloud"],
    "microsoft azure": ["azure"],
    "cloud computing": ["cloud"],
    "ci/cd": ["cicd", "ci cd", "continuous integration"],
    "rest api": ["rest", "rest apis", "restful api", "restful apis"],
    "bash": ["shell", "shell scripting"],
    "github actions": ["gh actions"],
}

# required skill -> candidate skills that imply it (canonical names)
IMPLIED_BY: dict[str, set[str]] = {
    "deep learning": {"pytorch", "tensorflow", "keras"},
    "machine learning": {"scikit-learn", "deep learning", "pytorch", "tensorflow", "keras", "xgboost"},
    "natural language processing": {"large language models", "transformers", "spacy", "nltk"},
    "sql": {"postgresql", "mysql", "sqlite"},
    "nosql": {"mongodb", "redis"},
    "rest api": {"fastapi", "flask", "django", "express"},
    "ci/cd": {"jenkins", "github actions", "gitlab ci"},
    "cloud computing": {"amazon web services", "google cloud platform", "microsoft azure"},
    "containerization": {"docker", "kubernetes"},
    "javascript": {"typescript"},
    "version control": {"git"},
}

_LOOKUP: dict[str, str] = {}
for _canon, _aliases in ALIASES.items():
    _LOOKUP[_canon] = _canon
    for _a in _aliases:
        _LOOKUP[_a] = _canon


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).casefold().strip()
    return re.sub(r"\s+", " ", s)


def canonical(skill: str) -> str:
    n = _norm(skill)
    if n in _LOOKUP:
        return _LOOKUP[n]
    n2 = n.replace("-", " ").replace("_", " ")
    return _LOOKUP.get(n2, n)


@dataclass(frozen=True)
class CandidateSkills:
    skills: frozenset[str]   # canonical names (listed skills + skills used in jobs)
    provided: bool           # True only if the candidate explicitly gave a skills list


@dataclass(frozen=True)
class SkillMatch:
    status: Tri
    matched_via: Optional[str] = None   # candidate skill that satisfied it
    inferred: bool = False


def candidate_skill_set(candidate: CandidateProfile) -> CandidateSkills:
    found: set[str] = set()
    for s in candidate.skills or []:
        found.add(canonical(s))
    for exp in candidate.work_experience or []:
        for s in exp.skills_used:
            found.add(canonical(s))
    return CandidateSkills(frozenset(found), provided=candidate.skills is not None)


def match_skill(required: str, cs: CandidateSkills) -> SkillMatch:
    req = canonical(required)

    if req in cs.skills:
        return SkillMatch(Tri.PASS, matched_via=req, inferred=False)

    for implier in sorted(IMPLIED_BY.get(req, set())):
        if implier in cs.skills:
            return SkillMatch(Tri.PASS, matched_via=implier, inferred=True)

    # Not found. Only a definite FAIL if we actually know their full skill list.
    return SkillMatch(Tri.FAIL if cs.provided else Tri.UNKNOWN)