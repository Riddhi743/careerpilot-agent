"""Three-valued logic. UNKNOWN is a first-class result so missing data
can never be silently treated as PASS or FAIL."""
from enum import Enum
from typing import Iterable


class Tri(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


def all_of(states: Iterable[Tri]) -> Tri:
    """Conjunction: any FAIL -> FAIL, else any UNKNOWN -> UNKNOWN, else PASS."""
    states = list(states)
    if any(s == Tri.FAIL for s in states):
        return Tri.FAIL
    if any(s == Tri.UNKNOWN for s in states):
        return Tri.UNKNOWN
    return Tri.PASS


def any_of(states: Iterable[Tri]) -> Tri:
    """Disjunction: any PASS -> PASS, else any UNKNOWN -> UNKNOWN, else FAIL.
    An empty set is FAIL (nothing satisfied the requirement)."""
    states = list(states)
    if any(s == Tri.PASS for s in states):
        return Tri.PASS
    if any(s == Tri.UNKNOWN for s in states):
        return Tri.UNKNOWN
    return Tri.FAIL