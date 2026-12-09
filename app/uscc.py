from __future__ import annotations

"""USCC (unified social credit code) validation per GB 32100-2016.

GB 32100-2016 clause 5.2: the first 17 positions of an 18-character code are
multiplied by the weights below, summed, reduced modulo 31, and mapped through
the check-character set to produce position 18. Position 18 is the check
character itself and therefore carries no weight: the table has 17 entries,
not 18, by definition of the standard.
"""

USCC_LENGTH = 18
# GB 32100-2016 check-character set: 31 characters, I/O/S/V/Z excluded.
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
assert len(CHARSET) == 31
USCC_CHECK_CHARS = CHARSET
# One weight for each of the 17 body positions; position 18 is the check digit.
USCC_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)  # 17 个


class UsccError(ValueError):
    """Raised when a unified social credit code fails format or check-digit validation."""


def _char_value(ch: str) -> int:
    try:
        return USCC_CHECK_CHARS.index(ch)
    except ValueError as exc:
        raise UsccError(f"unsupported character {ch!r} in USCC") from exc


def check_digit(body: str) -> str:
    if len(body) != 17:
        raise UsccError("check digit needs exactly 17 body characters")
    total = sum(_char_value(ch) * USCC_WEIGHTS[i] for i, ch in enumerate(body))
    return USCC_CHECK_CHARS[(31 - total % 31) % 31]


def validate_uscc(raw: str | None) -> str:
    if raw is None:
        raise UsccError("USCC is required")
    code = raw.strip().upper()
    if len(code) != USCC_LENGTH:
        raise UsccError("USCC must be exactly 18 characters")
    for ch in code:
        if ch not in USCC_CHECK_CHARS:
            raise UsccError(f"USCC contains a character outside GB 32100-2016 charset: {ch!r}")
    expected = check_digit(code[:17])
    if code[17] != expected:
        raise UsccError(f"USCC check digit mismatch: expected {expected}")
    return code
