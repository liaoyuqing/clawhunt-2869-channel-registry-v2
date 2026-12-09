from __future__ import annotations

import difflib
import random

import pytest

from app.uscc import CHARSET, USCC_CHECK_CHARS, UsccError, check_digit, validate_uscc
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


def test_charset_is_exactly_the_31_standard_characters() -> None:
    expected = "0123456789ABCDEFGHJKLMNPQRTUWXY"
    assert CHARSET == USCC_CHECK_CHARS
    assert len(CHARSET) == 31
    assert list(CHARSET) == list(expected)
    assert [d for d in difflib.ndiff(CHARSET, expected) if d[0] in "+-"] == []


def test_every_charset_character_can_be_a_valid_check_digit() -> None:
    rng = random.Random(20260909)
    seen = set()
    for target in CHARSET:
        for _ in range(20000):
            body = "".join(rng.choice(CHARSET) for _ in range(17))
            if check_digit(body) == target:
                assert validate_uscc(body + target) == body + target
                seen.add(target)
                break
        else:
            pytest.fail(f"no body produced check character {target!r}")
    assert seen == set(CHARSET)
    for _ in range(20000):
        body = "".join(rng.choice(CHARSET) for _ in range(17))
        if "G" in body:
            code = body + check_digit(body)
            assert validate_uscc(code) == code
            break
    else:
        pytest.fail("no valid body containing G was generated")
