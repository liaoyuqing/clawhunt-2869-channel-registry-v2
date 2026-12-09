from __future__ import annotations

"""Generate the six AC1 cases with the seeded USCC factory."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app.uscc import check_digit  # noqa: E402
from tests.fixtures.uscc_cases import PUBLIC_CASES  # noqa: E402
from tests.uscc_factory import SEED, generate_cases  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--positive", type=int, default=3)
    parser.add_argument("--negative", type=int, default=3)
    parser.add_argument("--http", action="store_true")
    args = parser.parse_args(argv)
    if args.positive != 3 or args.negative != 3:
        parser.error("AC1 is exactly 3 positive and 3 negative")
    cases = generate_cases(args.seed)
    client = None
    post_case = None
    payload = None
    if args.http:
        import ac1_http_cases  # noqa: WPS433

        client = ac1_http_cases.build_client()
        post_case = ac1_http_cases.post_case
        payload = ac1_http_cases.payload
    ok = True
    seq = 0
    try:
        for label, code, expected_status, expected, provided, parent, rule in cases["frozen"]:
            seq += 1
            suffix = ""
            if post_case is not None:
                response = post_case(client, payload(code, seq))
                suffix = f" http={response.status_code}"
                ok = ok and response.status_code == expected_status
            if label.startswith("positive"):
                computed = check_digit(code[:17])
                ok = ok and computed == code[17]
                print(f"case=positive code={code} check={computed}{suffix}")
            else:
                print(f"case=negative derived_from={parent} rule={rule} code={code} expected=422{suffix}")
        public_ok = 0
        for index, (code, expected) in enumerate(PUBLIC_CASES, start=1):
            seq += 1
            if post_case is not None:
                response = post_case(client, payload(code, 100 + index))
                ok = ok and response.status_code == 201
            if check_digit(code[:17]) == expected:
                public_ok += 1
        print(f"PUBLIC={public_ok}/4 (external oracle, not part of AC1 3+3)")
    finally:
        if client is not None:
            client.close()
    print(f"CHECK={'OK' if ok and public_ok == len(PUBLIC_CASES) else 'MISMATCH'}")
    print(f"GENERATED={cases['generated_total']} seed={cases['seed']}")
    return 0 if ok and public_ok == len(PUBLIC_CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())

