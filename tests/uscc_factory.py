from __future__ import annotations

"""Seeded USCC factory: random 18-char candidates, classified by the real check digit."""

import random
from typing import Any

from app.uscc import USCC_CHECK_CHARS, check_digit

# Fixed seed so every run regenerates the same six codes and the same counts.
SEED = 20260909


def make_valid(rng: random.Random) -> str:
    body = "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(17))
    return body + check_digit(body)


def make_bad_check_digit(rng: random.Random) -> tuple[str, str, str]:
    code = list(make_valid(rng))
    expected = code[17]
    code[17] = USCC_CHECK_CHARS[(USCC_CHECK_CHARS.index(code[17]) + 1) % len(USCC_CHECK_CHARS)]
    return "".join(code), expected, code[17]


def generate_cases(seed: int = SEED, limit: int = 100000) -> dict[str, Any]:
    rng = random.Random(seed)
    positives: list[str] = []
    negatives: list[str] = []
    details: list[dict[str, str]] = []
    examined = 0
    while (len(positives) < 3 or len(negatives) < 3) and examined < limit:
        code = "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(18))
        examined += 1
        expected = check_digit(code[:17])
        if code[17] == expected and len(positives) < 3:
            positives.append(code)
        elif code[17] != expected and len(negatives) < 3:
            negatives.append(code)
            details.append(
                {
                    "uscc": code,
                    "expected": expected,
                    "provided": code[17],
                    "position": "18",
                }
            )
    return {
        "seed": seed,
        "examined": examined,
        "positive": positives,
        "negative": negatives,
        "negative_detail": details,
    }


def distribution(seed: int, count: int = 200) -> dict[str, int]:
    rng = random.Random(seed)
    valid = 0
    for _ in range(count):
        code = "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(18))
        valid += 1 if code[17] == check_digit(code[:17]) else 0
    return {"count": count, "valid": valid, "invalid": count - valid}
