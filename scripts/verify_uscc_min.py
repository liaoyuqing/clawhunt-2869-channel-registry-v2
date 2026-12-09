#!/usr/bin/env python3
"""Standalone GB 32100-2016 check-digit demo; standard library only."""
C = "0123456789ABCDEFGHJKLMNPQRTUWXY"
W = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
CASES = (
    ("positive-1", "9N251CPL40HN0MRJUF", 201),
    ("positive-2", "A9EHH71AQ1AJM4FLXN", 201),
    ("positive-3", "GBL4W1PJ85UQ3X00NK", 201),
    ("negative-1", "225QH3F09MN07MUPJF", 422),
    ("negative-2", "QCEW659BPQD60FWTEJ", 422),
    ("negative-3", "7BG7FWWUHF6PL715X1", 422),
)

def check(body):
    total = sum(C.index(ch) * W[i] for i, ch in enumerate(body))
    return C[(31 - total % 31) % 31]

def ok(code):
    return len(code) == 18 and all(ch in C for ch in code) and code[17] == check(code[:17])

pos = neg = bad = 0
for name, code, want in CASES:
    got = 201 if ok(code) else 422
    pos += got == want == 201
    neg += got == want == 422
    bad += got != want
    print(f"{name} {code} expected={want} actual={got}")
print(f"RESULT: {'PASS' if not bad else 'FAIL'} cases={len(CASES)} positive={pos} negative={neg}")
raise SystemExit(1 if bad else 0)
