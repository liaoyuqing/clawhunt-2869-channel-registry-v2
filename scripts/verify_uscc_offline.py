#!/usr/bin/env python3
"""Offline USCC check-digit verifier (Python standard library only).

Runs without a database, FastAPI, Alembic, network access or environment
variables. It mirrors the served contract, which never normalises input
(no strip, no upper): a code is accepted only if it is exactly 18 characters
of the GB 32100-2016 set and its check digit matches. It proves the rule against:
  1. six frozen AC1 cases (three accepted, three check-digit-only negatives);
  2. four robustness edges (charset, truncation, lowercase, whitespace);
  3. four public registration codes with published check digits;
  4. every wrong character at position 18 (31 valid codes x 30 mutations).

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


def validate(raw: str) -> tuple[bool, str]:
    # No strip() and no upper(): the request value is judged as sent.
    if any(ch not in USCC_CHECK_CHARS for ch in raw):
        return False, "charset"
    if len(raw) != USCC_LENGTH:
        return False, "length"
    if raw[17] != check_digit(raw[:17]):
        return False, "check_digit"
    return True, ""


# Frozen AC1 cases: the HTTP tests read the same six codes from
# tests/fixtures/uscc_cases.py. Each negative keeps the parent's first 17
# characters and changes only position 18 to another valid character,
# so it fails on the check digit and nothing else.
FROZEN = (
    ("positive-1", "225QH3F09MN07MUPJ7", 201, ""),
    ("positive-2", "FQCEW659BPQD60FWTD", 201, ""),
    ("positive-3", "EJ7BG7FWWUHF6PL71K", 201, ""),
    ("negative-1", "225QH3F09MN07MUPJ8", 422, "check_digit"),
    ("negative-2", "FQCEW659BPQD60FWTF", 422, "check_digit"),
    ("negative-3", "EJ7BG7FWWUHF6PL71N", 422, "check_digit"),
)

# Robustness edges: NOT AC1 negatives; reported separately below.
# Lowercase and surrounding spaces are rejected, not normalised.
EDGE = (
    ("edge-charset", "FQCEW6Z9BPQD60FWTD", 422, "charset"),
    ("edge-truncated", "EJ7BG7FWWUHF6PL71", 422, "length"),
    ("edge-lowercase", "fqcew659bpqd60fwtd", 422, "charset"),
    ("edge-space", " EJ7BG7FWWUHF6PL71K ", 422, "charset"),
)

# Public samples; the expected character is printed in the published source.
PUBLIC = (
    ("public-1", "91350100M000100Y43", "GB 32100-2016 explanatory example"),
    ("public-2", "91330100799655058B", "public Hangzhou registration"),
    ("public-3", "91440300708461136T", "public Shenzhen registration"),
    ("public-4", "914403001922038216", "public Shenzhen registration"),
)


def main() -> int:
    rows: list[tuple[str, str, str, str, str, str, str, str]] = []
    failures = 0
    positive = negative = 0
    for name, code, expected_status, expected_reason in FROZEN:
        accepted, reason = validate(code)
        actual_status = 201 if accepted else 422
        verdict = 'OK' if (actual_status == expected_status and reason == expected_reason) else 'FAIL'
        failures += verdict != 'OK'
        positive += accepted
        negative += not accepted
        rows.append((name, code, str(expected_status), str(actual_status), str(not accepted), "False", reason or "-", verdict))
    for name, code, expected_status, expected_reason in EDGE:
        accepted, reason = validate(code)
        actual_status = 201 if accepted else 422
        verdict = 'OK' if (actual_status == expected_status and reason == expected_reason) else 'FAIL'
        failures += verdict != 'OK'
        rows.append((name, code, str(expected_status), str(actual_status), "False", "True", reason or "-", verdict))
    for name, code, source in PUBLIC:
        expected = check_digit(code[:17])
        ok, reason = validate(code)
        verdict = 'OK' if ok and code[17] == expected else 'FAIL'
        failures += verdict != 'OK'
        rows.append((name, code, "201/" + expected, "201/" + code[17], "False", "False", reason or "-", verdict))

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
            ok, reason = validate(code[:17] + ch)
            rejected += (not ok) and reason == "check_digit"
    mutation_ok = mutations == rejected == len(valid_codes) * 30
    failures += not mutation_ok

    header = f"{'case':<16}{'code':<20}{'expected':<10}{'actual':<10}{'ac1_negative':<15}{'edge_case':<11}{'reason':<12}verdict"
    print(header)
    for row in rows:
        print(f"{row[0]:<16}{row[1]:<20}{row[2]:<10}{row[3]:<10}{row[4]:<15}{row[5]:<11}{row[6]:<12}{row[7]}")
    print(f"mutation-18  {mutations} mutations, {rejected} rejected, verdict " + ("OK" if mutation_ok else "FAIL"))
    if failures:
        print(f"RESULT: FAIL cases={len(FROZEN)} positive={positive} negative={negative} mutations={mutations} public={len(PUBLIC)}")
        return 1
    print(f"RESULT: PASS cases={len(FROZEN)} positive={positive} negative={negative} mutations={mutations} public={len(PUBLIC)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
