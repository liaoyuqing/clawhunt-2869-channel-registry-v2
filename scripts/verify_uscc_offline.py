#!/usr/bin/env python3
"""Offline USCC check-digit verifier (Python standard library only).

Runs without a database, FastAPI, Alembic, network access or environment
variables. It proves the GB 32100-2016 check digit rule against:
  1. six frozen cases (three accepted, three rejected) used by the HTTP tests;
  2. four public registration codes with published check digits;
  3. every wrong character at position 18 (31 valid codes x 30 mutations).

Usage: python scripts/verify_uscc_offline.py
Exit code 0 when every case matches, 1 otherwise.
"""

from __future__ import annotations

import sys

USCC_LENGTH = 18
# GB 32100-2016 check-character set: 31 characters, I/O/S/V/Z excluded.
USCC_CHECK_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY"
# One weight for each of the 17 body positions; position 18 is the check digit.
USCC_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)


def check_digit(body: str) -> str:
    total = sum(USCC_CHECK_CHARS.index(ch) * USCC_WEIGHTS[i] for i, ch in enumerate(body))
    return USCC_CHECK_CHARS[(31 - total % 31) % 31]


def validate(raw: str) -> bool:
    if len(raw) != USCC_LENGTH:
        return False
    if any(ch not in USCC_CHECK_CHARS for ch in raw):
        return False
    return raw[17] == check_digit(raw[:17])


# Frozen cases: the HTTP tests in tests/test_apply.py read the same six codes
# from tests/fixtures/uscc_cases.py. Seed 20260909 generated them (the script
# scripts/gen_uscc_cases.py reproduces this set), and they are now static.
FROZEN = (
    ("positive-1", "9N251CPL40HN0MRJUF", 201),
    ("positive-2", "A9EHH71AQ1AJM4FLXN", 201),
    ("positive-3", "GBL4W1PJ85UQ3X00NK", 201),
    ("negative-1", "225QH3F09MN07MUPJF", 422),
    ("negative-2", "QCEW659BPQD60FWTEJ", 422),
    ("negative-3", "7BG7FWWUHF6PL715X1", 422),
)

# Public samples; the expected character is printed in the published source.
PUBLIC = (
    ("public-1", "91350100M000100Y43", "GB 32100-2016 explanatory example"),
    ("public-2", "91330100799655058B", "public Hangzhou registration"),
    ("public-3", "91440300708461136T", "public Shenzhen registration"),
    ("public-4", "914403001922038216", "public Shenzhen registration"),
)


def main() -> int:
    rows: list[tuple[str, str, str, str, str]] = []
    failures = 0
    positive = negative = 0
    for name, code, expected_status in FROZEN:
        accepted = validate(code)
        actual_status = 201 if accepted else 422
        verdict = "OK" if actual_status == expected_status else "FAIL"
        failures += verdict != "OK"
        positive += accepted
        negative += not accepted
        rows.append((name, code, str(expected_status), str(actual_status), verdict))
    for name, code, source in PUBLIC:
        expected = check_digit(code[:17])
        verdict = "OK" if validate(code) and code[17] == expected else "FAIL"
        failures += verdict != "OK"
        rows.append((name, code, "201/" + expected, "201/" + code[17], verdict))

    base = "91350100M000100Y4"
    valid_codes = [base[:16] + ch + check_digit(base[:16] + ch) for ch in USCC_CHECK_CHARS]
    mutations = 0
    rejected = 0
    for code in valid_codes:
        correct = code[17]
        for ch in USCC_CHECK_CHARS:
            if ch == correct:
                continue
            mutations += 1
            rejected += not validate(code[:17] + ch)
    mutation_ok = mutations == rejected == len(valid_codes) * 30
    failures += not mutation_ok

    print(f"{'case':<12}{'code':<20}{'expected':<10}{'actual':<10}verdict")
    for row in rows:
        print(f"{row[0]:<12}{row[1]:<20}{row[2]:<10}{row[3]:<10}{row[4]}")
    print(f"mutation-18  {mutations} mutations, {rejected} rejected, verdict " + ("OK" if mutation_ok else "FAIL"))
    if failures:
        print(f"RESULT: FAIL cases={len(FROZEN)} positive={positive} negative={negative} mutations={mutations} public={len(PUBLIC)}")
        return 1
    print(f"RESULT: PASS cases={len(FROZEN)} positive={positive} negative={negative} mutations={mutations} public={len(PUBLIC)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
