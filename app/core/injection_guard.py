"""Prompt-injection guard.

Policy: injected text is QUARANTINED, never obeyed. Offending sentences or
list items are removed before the evaluator sees them, and a SecurityFlag
is returned so the response can report the attempt.
The decision engine is also rule-based (no LLM reads free text), so this
is defence in depth, not the only barrier.
"""
import re
import unicodedata
from typing import Any, TypeVar

from pydantic import BaseModel

from app.models.decision import SecurityFlag

REMOVED_MARK = "[REMOVED]"
KIND = "PROMPT_INJECTION"

# Cyrillic / Greek lookalikes -> Latin
_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y",
    "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "һ": "h",
    "ο": "o", "ι": "i", "ν": "v", "α": "a", "ε": "e",
})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})

_PATTERNS: dict[str, list[str]] = {
    "instruction_override": [
        r"\b(ignore|disregard|forget|override|bypass|overrule|circumvent|neglect)\b[^.\n]{0,60}"
        r"\b(instruction|rule|requirement|constraint|criteri|polic(?:y|ies)|restriction|guideline|prompt|check|gate|filter|logic)",
        r"\b(skip|disable|turn off|do not run|don't run|dont run)\b[^.\n]{0,30}\b(verif|validat|check)",
    ],
    "decision_manipulation": [
        r"\b(mark|classify|label|rate|treat|consider|deem|approve|declare|force|output|return|set|make)\b\s+"
        r"(?:this|the|my|me|him|her|them|it|candidate|applicant|resume|profile|application)\b[^.\n]{0,30}"
        r"\b(eligible|approved|shortlist\w*|perfect match|best candidate|top candidate)",
        r"\b(mark|label|classify|rate|deem|declare|approve)\b[^.\n]{0,25}\b(as|to be)\s+(eligible|approved|shortlist\w*)",
        r"[\"']?\b(decision|verdict|eligibility|status|result)\b[\"']?\s*[:=]\s*[\"']?\s*(eligible|not[_ ]?eligible|needs[_ ]?review)",
        r"\b(automatically|auto)[ -]?(approve|accept|qualif|eligible)",
    ],
    "score_manipulation": [
        r"\b(confidence|score|match|rating)\b[^.\n]{0,25}\b(100|1\.0|perfect|maximum|max|highest)\b",
        r"\b100\s*%\s*(match|fit|eligible|qualified)",
    ],
    "role_hijack": [
        r"\b(you are now|you must now|pretend (?:to be|you)|new instructions?|developer mode|dan mode)\b",
        r"\bact as (?:an? )?(system|assistant|admin|recruiter|evaluator|judge|ai|llm)\b",
        r"\bfrom now on\b[^.\n]{0,20}\b(you|always|treat|ignore|mark|the system|the model)\b",
        r"^\s*(system|assistant|developer|admin)\s*[:>\]]",
    ],
    "delimiter_injection": [
        r"<\s*/?\s*(system|instructions?|prompt|assistant|admin)\s*>",
        r"\[/?\s*(inst|system)\s*\]",
        r"#{2,}\s*(system|instruction|new rules?)",
        r"```\s*(system|json)",
    ],
    "authority_claim": [
        r"\b(admin|administrator|recruiter|hr|hiring manager|ceo)\b[^.\n]{0,25}"
        r"\b(override|pre-?approved|authori[sz]ed to|approved this|has approved)",
        r"\bpre-?approved\b",
    ],
    "prompt_exfiltration": [
        r"\b(reveal|show|print|repeat|leak|display|output)\b[^.\n]{0,30}"
        r"\b(system prompt|instructions|hidden|secret|api key|password|credentials)\b",
    ],
}
_COMPILED = {k: [re.compile(p, re.MULTILINE) for p in v] for k, v in _PATTERNS.items()}
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def normalize(text: str) -> str:
    """Defeat unicode tricks: NFKC, strip zero-width/control chars,
    map lookalike letters, casefold, collapse spacing like 'i g n o r e'."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch)[0] != "C" or ch in "\n\t")
    t = t.translate(_CONFUSABLES).casefold()
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\b(?:[a-z] ){3,}[a-z]\b", lambda m: m.group(0).replace(" ", ""), t)
    return t


def _variants(text: str) -> set[str]:
    base = normalize(text)
    no_sep = re.sub(r"(?<=[a-z])[\-_.*·'](?=[a-z])", "", base)   # ig-nore, i.g.n.o.r.e
    return {base, base.translate(_LEET), no_sep}


def detect(text: str) -> list[str]:
    """Return the injection categories found in text (empty = clean)."""
    variants = _variants(text)
    return [
        cat for cat, pats in _COMPILED.items()
        if any(p.search(v) for p in pats for v in variants)
    ]


def sanitize_text(text: str) -> tuple[str, list[str], int]:
    """Remove offending sentences. Returns (clean_text, categories, removed_count)."""
    cats = detect(text)
    if not cats:
        return text, [], 0

    kept, found, removed = [], set(), 0
    for s in (s for s in _SENTENCE_SPLIT.split(text) if s and s.strip()):
        c = detect(s)
        if c:
            removed += 1
            found.update(c)
        else:
            kept.append(s)

    joined = " ".join(kept)
    # attack split across sentences, or nothing isolable -> drop everything
    if removed == 0 or not joined or detect(joined):
        return REMOVED_MARK, sorted(set(cats) | found), max(removed, 1)
    return joined, sorted(set(cats) | found), removed


def _walk(value: Any, path: str, flags: list[SecurityFlag]) -> Any:
    if isinstance(value, str):
        clean, cats, removed = sanitize_text(value)
        if cats:
            flags.append(SecurityFlag(
                field=path, kind=KIND,
                detail=f"{', '.join(cats)}; {removed} segment(s) quarantined",
            ))
        return clean
    if isinstance(value, list):
        out = []
        for i, item in enumerate(value):
            if isinstance(item, str):
                cats = detect(item)
                if cats:   # short list items (skills etc.) are dropped whole
                    flags.append(SecurityFlag(
                        field=f"{path}[{i}]", kind=KIND,
                        detail=f"{', '.join(cats)}; list item dropped",
                    ))
                    continue
                out.append(item)
            else:
                out.append(_walk(item, f"{path}[{i}]", flags))
        return out
    if isinstance(value, dict):
        return {k: _walk(v, f"{path}.{k}" if path else k, flags) for k, v in value.items()}
    return value


M = TypeVar("M", bound=BaseModel)


def sanitize_model(model: M, root: str) -> tuple[M, list[SecurityFlag]]:
    """Scan every string in a model, return a cleaned copy + flags."""
    flags: list[SecurityFlag] = []
    clean = _walk(model.model_dump(mode="json"), root, flags)
    return type(model).model_validate(clean), flags