from __future__ import annotations

"""USCC (unified social credit code) validation per GB 32100-2016.

GB 32100-2016 clause 5.2: the first 17 positions of an 18-character code are
multiplied by the weights below, summed, reduced modulo 31, and mapped through
the check-character set to produce position 18. Position 18 is the check
character itself and therefore carries no weight: the table has 17 entries,
not 18, by definition of the standard.

The server never normalises input: no strip, no case folding. The stored value
is exactly the request value, so one subject cannot appear in several forms.
"""

USCC_LENGTH = 18
# GB 32100-2016 check digit charset: 31 chars, I/O/S/V/Z excluded; Q is at index 24, Z is not.
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
assert len(CHARSET) == 31
USCC_CHECK_CHARS = CHARSET
# One weight for each of the 17 body positions; position 18 is the check digit.
# GB 32100-2016 校验码：check = (31 - (sum(W[i] * c[i] for i in range(17)) % 31)) % 31
# W = (1, 3, 9, 27, ...) 共 17 个元素，W[i] = 3**i mod 31；字符集 31 位，排除 I/O/S/V/Z
USCC_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)  # 17 个


class UsccError(ValueError):
    """Raised when a unified social credit code fails format or check-digit validation."""

    def __init__(self, message: str, *, code: str = "USCC_INVALID", index: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.index = index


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


# imports
#   UsccError: defined in this module; USCC_CHECK_CHARS / USCC_LENGTH /
#   check_digit: defined above. Caller: from app.uscc import validate_uscc
def validate_uscc(raw: str | None) -> str:
    """Return the code unchanged, or raise UsccError with the first bad index."""
    if raw is None:
        raise UsccError("USCC is required", code="USCC_FORMAT_INVALID")
    for index, ch in enumerate(raw):
        if ch not in USCC_CHECK_CHARS:
            raise UsccError(
                f"USCC contains a character outside GB 32100-2016 charset: {ch!r}",
                code="USCC_FORMAT_INVALID",
                index=index,
            )
    if len(raw) != USCC_LENGTH:
        raise UsccError(
            f"USCC must be exactly 18 characters, got {len(raw)}",
            code="USCC_FORMAT_INVALID",
            index=min(len(raw), USCC_LENGTH),
        )
    expected = check_digit(raw[:17])
    if raw[17] != expected:
        raise UsccError(
            f"USCC check digit mismatch: expected {expected}",
            code="USCC_CHECK_DIGIT_INVALID",
            index=17,
        )
    return raw
