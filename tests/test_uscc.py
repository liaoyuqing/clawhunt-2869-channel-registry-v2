from __future__ import annotations

import pytest

from app.uscc import USCC_CHECK_CHARS, UsccError, check_digit, validate_uscc
from tests.uscc_factory import SEED, generate_cases

CASES = generate_cases()


def test_factory_is_deterministic() -> None:
    assert generate_cases() == generate_cases()
    assert CASES["seed"] == SEED


@pytest.mark.parametrize("code", CASES["positive"])
def test_three_valid_codes_pass(code: str) -> None:
    assert validate_uscc(code) == code
    assert code[17] == check_digit(code[:17])


@pytest.mark.parametrize("row", CASES["negative_detail"])
def test_three_bad_check_digits_rejected(row: dict[str, str]) -> None:
    expected_message = {
        "check_digit_replacement": "check digit mismatch",
        "charset_outside": "outside GB 32100-2016 charset",
        "truncated_17": "exactly 18",
    }[row["mutation_rule"]]
    with pytest.raises(UsccError) as caught:
        validate_uscc(row["uscc"])
    assert expected_message in str(caught.value)
    assert validate_uscc(row["derived_from"]) == row["derived_from"]


def test_length_and_charset_are_enforced() -> None:
    good = CASES["positive"][0]
    with pytest.raises(UsccError, match="exactly 18"):
        validate_uscc(good[:17])
    with pytest.raises(UsccError, match="outside GB 32100-2016"):
        validate_uscc(good[:17] + "I")
    assert "I" not in USCC_CHECK_CHARS


def test_lowercase_is_normalised() -> None:
    code = CASES["positive"][1]
    assert validate_uscc(code.lower()) == code