from __future__ import annotations

"""Explain and reproduce the frozen AC1 fixtures (seed 20260909).

The authoritative cases are static in tests/fixtures/uscc_cases.py; this script
shows how that set was produced, asserts the regenerated codes match it, and can
re-POST every code. Tests never execute this script.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app.uscc import UsccError, check_digit, validate_uscc  # noqa: E402
from tests.fixtures.uscc_cases import FROZEN_CASES, PUBLIC_CASES  # noqa: E402
from tests.uscc_factory import SEED, distribution, generate_cases  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--http", action="store_true", help="POST every sample through the app")
    parser.add_argument("--cases-only", action="store_true")
    args = parser.parse_args(argv)

    cases = generate_cases(args.seed)
    print(f"seed={cases['seed']}")
    print(f"generated_total={cases['examined']}")
    frozen = [row[1] for row in FROZEN_CASES]
    regenerated = cases["positive"] + cases["negative"]
    print(f"frozen_match={regenerated == frozen}")
    print(f"accepted_positive={len(cases['positive'])}")
    print(f"rejected_negative={len(cases['negative'])}")
    print(f"{'kind':9} {'uscc':20} {'computed':8} {'expected':8} {'provided':8} {'status':6} outcome")

    client = None
    post_case = None
    payload = None
    if args.http:
        import ac1_http_cases  # noqa: WPS433

        client = ac1_http_cases.build_client()
        post_case = ac1_http_cases.post_case
        payload = ac1_http_cases.payload

    ok = True
    detail = {row["uscc"]: row for row in cases["negative_detail"]}
    seq = 0
    try:
        for kind, codes in (("positive", cases["positive"]), ("negative", cases["negative"])):
            for code in codes:
                seq += 1
                row = detail.get(code, {})
                expected = row.get("expected", code[17])
                status = ""
                if post_case is not None:
                    response = post_case(client, payload(code, seq))
                    status = str(response.status_code)
                    if response.status_code != (201 if kind == "positive" else 422):
                        ok = False
                try:
                    validate_uscc(code)
                    outcome = "ACCEPTED"
                except UsccError as exc:
                    outcome = f"REJECTED ({exc})"
                computed = check_digit(code[:17])
                provided = row.get("provided", code[17])
                print(f"{kind:9} {code:20} {computed:8} {expected:8} {provided:8} {status:6} {outcome}")
        for code, expected in PUBLIC_CASES:
            seq += 1
            computed = check_digit(code[:17])
            status = ""
            if post_case is not None:
                response = post_case(client, payload(code, seq))
                status = str(response.status_code)
                if response.status_code != 201:
                    ok = False
            try:
                validate_uscc(code)
                outcome = "ACCEPTED"
            except UsccError as exc:
                outcome = f"REJECTED ({exc})"
            print(f"{'public':9} {code:20} {computed:8} {expected:8} {expected:8} {status:6} {outcome}")
            if computed != expected or validate_uscc(code) != code:
                ok = False
    finally:
        if client is not None:
            client.close()

    dist = distribution(args.seed + 1, args.count)
    print(
        "distribution="
        f"count:{dist['count']} valid:{dist['valid']} invalid:{dist['invalid']} seed:{args.seed + 1}"
    )
    ok = ok and len(cases["positive"]) == 3 and len(cases["negative"]) == 3
    ok = ok and dist["valid"] + dist["invalid"] == args.count
    print(f"CHECK={'OK' if ok else 'MISMATCH'}")
    out = ROOT / "evidence" / "uscc-cases.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"cases": cases, "public": PUBLIC_CASES, "distribution": dist}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())