"""Central configuration. Every tunable lives here so the confidence
calculation and limits are documented in one place."""

# --- Requirement weights (used for coverage and soft score) ---
HARD_WEIGHT = 3
SOFT_WEIGHT = 1

# --- Confidence calculation (documented in README) ---
ELIGIBLE_BASE = 0.80            # confidence = coverage * (BASE + SOFT_SHARE * soft_score)
ELIGIBLE_SOFT_SHARE = 0.20
NOT_ELIGIBLE_FLOOR = 0.90       # a verified HARD FAIL is decisive
NEEDS_REVIEW_CAP = 0.60
PENALTY_INJECTION = 0.05
PENALTY_INFERRED = 0.10

# --- Input limits (reliability / abuse protection) ---
MAX_LIST_ITEMS = 100
MAX_SHORT_TEXT = 100
MAX_LONG_TEXT = 2000
MAX_EXPERIENCE_MONTHS = 600
MAX_NOTICE_DAYS = 365
MAX_REQUEST_BYTES = 200_000

IMMEDIATE_JOINER_MAX_DAYS = 15   # "immediate joiners" restriction caps the notice period at this