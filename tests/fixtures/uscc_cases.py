"""Public USCC oracles and the seeded AC1 fixture.

PUBLIC_CASES are external samples: 91350100M000100Y43 (GB 32100-2016
example, check 3), 91330100799655058B (B), 91440300708461136T (T),
914403001922038216 (6). The review-supplied 91350211M000100Y43
computes 6, and 91110108MA01FZ21T2 contains Z, so neither is valid.
"""

PUBLIC_CASES: tuple[tuple[str, str], ...] = (
    ("91350100M000100Y43", "3"),
    ("91330100799655058B", "B"),
    ("91440300708461136T", "T"),
    ("914403001922038216", "6"),
)
from tests.uscc_factory import generate_cases

# Generated at import time by the same seeded factory used by the CLI and
# tests; seed 20260909 makes the result deterministic. Each negative keeps the
# parent's first 17 body characters and changes only the check digit.
FROZEN_CASES = generate_cases(seed=20260909)["frozen"]

# Robustness only: these are NOT AC1 negatives (not check-digit-only, 18-char,
# in-charset codes). They exercise length, charset, casing and whitespace; the
# server rejects each one instead of normalising it into a valid subject.
EDGE_CASES: tuple[tuple[str, str, int, str], ...] = (
    ("edge-charset-z", "FQCEW6Z9BPQD60FWTD", 422, "charset_outside"),
    ("edge-truncated-17", "EJ7BG7FWWUHF6PL71", 422, "truncated_17"),
    ("edge-lowercase", "fqcew659bpqd60fwtd", 422, "lowercase_rejected"),
    ("edge-space", " EJ7BG7FWWUHF6PL71K ", 422, "surrounding_space_rejected"),
)
