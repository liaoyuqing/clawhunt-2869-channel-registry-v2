from __future__ import annotations

"""Print the six AC1 verdicts of the frozen factory (seed 20260909).

Positives: 17 random body characters plus the check digit computed with the
GB 32100-2016 weights. Negatives: keep the parent body, recompute the same
check digit, then replace position 18 with another charset character, so the
only difference is the check digit. Each line is a real validate_uscc() result.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.uscc import UsccError, validate_uscc  # noqa: E402
from tests.uscc_factory import SEED, generate_cases  # noqa: E402


def main() -> int:
    ok = True
    for label, code, expected_status, expected, provided, parent, rule in generate_cases(
        SEED
    )["frozen"]:
        expect = expected_status == 201
        try:
            validate_uscc(code)
            got = True
        except UsccError:
            got = False
        ok = ok and got == expect
        if expect:
            print(f"code={code} expect=True got={got}")
        else:
            print(f"code={code} expect=False got={got} reason={rule}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
