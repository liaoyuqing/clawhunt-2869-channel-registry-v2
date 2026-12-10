"""Print the six AC1 verdicts. Standard library only: no repository import."""

from __future__ import annotations

import random

CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
SEED = 20260909
# 91 = 企业登记; 330100 / 440300 / 350100 = 杭州 / 深圳 / 福州 的真实行政区划码.
PREFIXES = ("91330100", "91440300", "91350100")


def check_digit(body: str) -> str:
    """GB 32100-2016: position 18 = 31 - (sum(W_i * c_i) mod 31), mod 31 again."""
    total = sum(WEIGHTS[i] * CHARSET.index(body[i]) for i in range(17))
    return CHARSET[(31 - total % 31) % 31]


def main() -> int:
    rng = random.Random(SEED)
    positives: list[str] = []
    for prefix in PREFIXES:
        body = prefix + "".join(rng.choice(CHARSET) for _ in range(9))
        positives.append(body + check_digit(body))
    ok = True
    for code in positives:
        assert code[:2] in ("91", "92") and code[2:8].isdigit(), code
        got = check_digit(code[:17]) == code[17]
        ok = ok and got
        print(f"code={code} expect=True got={got} reason=none")
    for parent in positives:
        expected = check_digit(parent[:17])
        provided = CHARSET[(CHARSET.index(expected) + 1) % len(CHARSET)]
        got = check_digit(parent[:17] + provided) == provided
        ok = ok and not got
        print(f"code={parent[:17]}{provided} expect=False got={got} reason=check_digit")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
