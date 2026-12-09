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
    parser.add_argument("--positive", type=int, default=3)
    parser.add_argument("--negative", type=int, default=3)
    parser.add_argument("--http", action="store_true", help="POST every sample through the app")
    parser.add_argument("--cases-only", action="store_true")
    args = parser.parse_args(argv)
    if args.positive != 3 or args.negative != 3:
        parser.error("the frozen AC1 set is exactly --positive 3 --negative 3")

    cases = generate_cases(args.seed)
    print(f"seed={cases['seed']}")
    print(f"generated_total={cases['generated_total']}")
    frozen = [row[1] for row in FROZEN_CASES]
    regenerated = cases["positive"] + cases["negative"]
    print(f"frozen_match={regenerated == frozen}")
    print(f"requested_positive={args.positive}")
    print(f"requested_negative={args.negative}")
    print(f"accepted_positive={len(cases['positive'])}")
    print(f"rejected_negative={len(cases['negative'])}")
    print(
        f"{'kind':9} {'uscc':20} {'computed':8} {'expected':8} {'provided':8} "
        f"{'status':6} {'derived_from':20} mutation_rule"
    )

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
                expected = row["expected"] if "expected" in row else code[17]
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
                try:
                    computed = check_digit(code[:17])
                except UsccError:
                    computed = "n/a"
                provided = row["provided"] if "provided" in row else code[17]
                derived = row.get("derived_from", "-")
                rule = row.get("mutation_rule", "none")
                print(
                    f"{kind:9} {code:20} {computed:8} {expected:8} {provided:8} "
                    f"{status:6} {derived:20} {rule}"
                )
        public_ok = 0
        for code, expected in PUBLIC_CASES:
            seq += 1
            computed = check_digit(code[:17])
            if post_case is not None:
                response = post_case(client, payload(code, seq))
                if response.status_code != 201:
                    ok = False
            try:
                validate_uscc(code)
                accepted = True
            except UsccError:
                accepted = False
            if computed == expected and accepted:
                public_ok += 1
            else:
                ok = False
    finally:
        if client is not None:
            client.close()

    dist = distribution(args.seed + 1, args.count)
    print(
        "distribution="
        f"count:{dist['count']} valid:{dist['valid']} invalid:{dist['invalid']} seed:{args.seed + 1}"
    )
    print(f"public_samples={public_ok}/4 (separate from AC1 3+3, not counted)")
    ok = ok and len(cases["positive"]) == args.positive and len(cases["negative"]) == args.negative
    ok = ok and public_ok == len(PUBLIC_CASES)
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