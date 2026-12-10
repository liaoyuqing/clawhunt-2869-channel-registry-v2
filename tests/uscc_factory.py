from __future__ import annotations

"""Seeded USCC factory: generate valid codes, then derive three mutations."""

import random
from typing import Any

from app.uscc import USCC_CHECK_CHARS, check_digit

# Fixed seed so every run regenerates the same three valid codes and mutations.
SEED = 20260909
MUTATION_RULES = ("check_digit",)
# 91 = 企业登记, 330100 / 440300 / 350100 = 杭州 / 深圳 / 福州 的真实行政区划码.
PREFIXES = ("91330100", "91440300", "91350100")
ADMIN_DIVISIONS = ("330100", "440300", "350100")
BODY_TAIL = 9


def make_valid(rng: random.Random) -> str:
    """A structurally legal code: 91 + 6-digit division + 9 chars + check."""
    prefix = rng.choice(PREFIXES)
    body = prefix + "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(BODY_TAIL))
    return body + check_digit(body)


def _derive(parent: str) -> dict[str, str]:
    """Derive an AC1 negative: shift only position 18 by one charset step."""
    expected = check_digit(parent[:17])
    provided = USCC_CHECK_CHARS[(USCC_CHECK_CHARS.index(expected) + 1) % len(USCC_CHECK_CHARS)]
    return {
        "uscc": parent[:17] + provided,
        "expected": expected,
        "provided": provided,
        "position": "18",
        "mutation_rule": MUTATION_RULES[0],
    }


def make_bad_check_digit(rng: random.Random) -> tuple[str, str, str]:
    code = list(make_valid(rng))
    expected = code[17]
    code[17] = USCC_CHECK_CHARS[(USCC_CHECK_CHARS.index(code[17]) + 1) % len(USCC_CHECK_CHARS)]
    return "".join(code), expected, code[17]


def generate_cases(seed: int = SEED, limit: int = 100000) -> dict[str, Any]:
    rng = random.Random(seed)
    positives: list[str] = []
    examined = 0
    while len(positives) < 3 and examined < limit:
        prefix = PREFIXES[examined % len(PREFIXES)]
        body = prefix + "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(BODY_TAIL))
        examined += 1
        candidate = body + check_digit(body)
        if candidate not in positives:
            positives.append(candidate)
    negatives: list[str] = []
    details: list[dict[str, str]] = []
    for parent in positives:
        row = _derive(parent)
        row["derived_from"] = parent
        negatives.append(row["uscc"])
        details.append(row)
    frozen: list[tuple[str, str, int, str, str, str, str]] = []
    for index, code in enumerate(positives, start=1):
        frozen.append((f"positive-{index}", code, 201, code[17], code[17], "-", "none"))
    for index, row in enumerate(details, start=1):
        frozen.append(
            (
                f"negative-{index}",
                row["uscc"],
                422,
                row["expected"],
                row["provided"],
                row["derived_from"],
                row["mutation_rule"],
            )
        )
    return {
        "seed": seed,
        "examined": examined,
        "positive": positives,
        "negative": negatives,
        "negative_detail": details,
        "frozen": tuple(frozen),
        "generated_total": len(positives) + len(negatives),
    }


def distribution(seed: int, count: int = 200) -> dict[str, int]:
    rng = random.Random(seed)
    valid = 0
    for _ in range(count):
        code = "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(18))
        valid += 1 if code[17] == check_digit(code[:17]) else 0
    return {"count": count, "valid": valid, "invalid": count - valid}