from __future__ import annotations

"""Seeded USCC factory: generate valid codes, then derive three mutations."""

import random
from typing import Any

from app.uscc import USCC_CHECK_CHARS, check_digit

# Fixed seed so every run regenerates the same three valid codes and mutations.
SEED = 20260909
MUTATION_RULES = ("check_digit",)


def make_valid(rng: random.Random) -> str:
    body = "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(17))
    return body + check_digit(body)


def _derive(parent: str, index: int) -> dict[str, str]:
    """Derive an AC1 negative: recompute the check digit, then replace it."""
    expected = check_digit(parent[:17])
    provided = USCC_CHECK_CHARS[(USCC_CHECK_CHARS.index(expected) + index + 1) % len(USCC_CHECK_CHARS)]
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
        candidate = make_valid(rng)
        examined += 1
        if candidate not in positives:
            positives.append(candidate)
    negatives: list[str] = []
    details: list[dict[str, str]] = []
    for index, parent in enumerate(positives):
        row = _derive(parent, index)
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
