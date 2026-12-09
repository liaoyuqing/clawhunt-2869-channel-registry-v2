from __future__ import annotations

import random

import pytest

from app.uscc import USCC_CHECK_CHARS, UsccError, check_digit, validate_uscc
from tests.fixtures.uscc_cases import PUBLIC_CASES


@pytest.mark.parametrize("code,expected", PUBLIC_CASES)
def test_public_sample_matches_the_published_check_character(code: str, expected: str) -> None:
    assert code[17] == expected
    assert check_digit(code[:17]) == expected
    assert validate_uscc(code) == code


def test_every_other_check_character_is_rejected() -> None:
    rng = random.Random(20260909)
    valid = [code for code, _ in PUBLIC_CASES]
    while len(valid) < 31:
        body = "".join(rng.choice(USCC_CHECK_CHARS) for _ in range(17))
        valid.append(body + check_digit(body))
    for code in valid:
        assert validate_uscc(code) == code
        for ch in USCC_CHECK_CHARS:
            if ch == code[17]:
                continue
            with pytest.raises(UsccError, match="check digit mismatch"):
                validate_uscc(code[:17] + ch)


def test_public_samples_have_distinct_prefixes() -> None:
    prefixes = {code[:17] for code, _ in PUBLIC_CASES}
    assert len(prefixes) == len(PUBLIC_CASES)
