"""Public USCC samples used as external oracles for the check-digit tests.

Provenance (expected character is the one printed in the published source, not
computed by this repository):
- 91350100M000100Y43: GB 32100-2016 explanatory example (check digit 3).
- 91330100799655058B: public business registration of a well-known Hangzhou firm.
- 91440300708461136T: public business registration of a well-known Shenzhen firm.
- 914403001922038216: public business registration of another Shenzhen firm.

Note: the three codes supplied in review feedback (91350211M000100Y43,
91350100M000100Y43, 91110108MA01FZ21T2) were checked against this oracle. The
first computes check digit 6 but was published with 3, and the third contains
the letter Z, which GB 32100-2016 excludes from the character set, so neither
can serve as a positive sample.
"""

PUBLIC_CASES: tuple[tuple[str, str], ...] = (
    ("91350100M000100Y43", "3"),
    ("91330100799655058B", "B"),
    ("91440300708461136T", "T"),
    ("914403001922038216", "6"),
)
# Frozen cases used by the HTTP tests. These six codes were produced once with
# random.Random(20260909) and are now static: tests/test_apply.py reads this
# tuple directly, so verifying AC1 never depends on running a generator.
# expected_status is the HTTP status the apply endpoint must return.
FROZEN_CASES: tuple[tuple[str, str, int, str, str], ...] = (
    ("positive-1", "9N251CPL40HN0MRJUF", 201, "F", "F"),
    ("positive-2", "A9EHH71AQ1AJM4FLXN", 201, "N", "N"),
    ("positive-3", "GBL4W1PJ85UQ3X00NK", 201, "K", "K"),
    ("negative-1", "225QH3F09MN07MUPJF", 422, "7", "F"),
    ("negative-2", "QCEW659BPQD60FWTEJ", 422, "A", "J"),
    ("negative-3", "7BG7FWWUHF6PL715X1", 422, "K", "1"),
)
