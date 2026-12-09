from __future__ import annotations

import pytest

from app.uscc import USCC_CHECK_CHARS, UsccError, _char_value, check_digit, validate_uscc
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
    assert row["mutation_rule"] == "check_digit"
    assert row["uscc"][:17] == row["derived_from"][:17]
    assert row["uscc"][17] != row["expected"]
    with pytest.raises(UsccError, match="check digit mismatch"):
        validate_uscc(row["uscc"])
    assert validate_uscc(row["derived_from"]) == row["derived_from"]


def test_length_and_charset_are_enforced() -> None:
    good = CASES["positive"][0]
    with pytest.raises(UsccError, match="exactly 18"):
        validate_uscc(good[:17])
    with pytest.raises(UsccError, match="outside GB 32100-2016"):
        validate_uscc(good[:17] + "I")
    assert "I" not in USCC_CHECK_CHARS


def test_charset_matches_gb32100_literal() -> None:
    assert len(USCC_CHECK_CHARS) == 31
    assert set(USCC_CHECK_CHARS) == set("0123456789ABCDEFGHJKLMNPQRTUWXY")
    assert not ({"I", "O", "S", "V", "Z"} & set(USCC_CHECK_CHARS))
    assert {"Q", "U", "W", "X", "Y"} <= set(USCC_CHECK_CHARS)


def test_char_value_of_q_is_24() -> None:
    assert _char_value("Q") == 24
    assert USCC_CHECK_CHARS[24] == "Q"


def test_lowercase_is_rejected() -> None:
    code = CASES["positive"][1]
    with pytest.raises(UsccError, match="outside GB 32100-2016"):
        validate_uscc(code.lower())

def test_sample_codes_are_uppercase() -> None:
    for code in CASES["positive"] + CASES["negative"]:
        assert code.isupper() and code == code.upper()
        with pytest.raises(UsccError) as excinfo:
            validate_uscc(code.lower())
        assert excinfo.value.code == "USCC_FORMAT_INVALID"
