from __future__ import annotations

"""AC1 evidence: POST the six seeded USCC codes through the real FastAPI app."""

import argparse
import json
import secrets
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import ActorAccount, ActorKey  # noqa: E402
from app.security import body_sha256, build_signature  # noqa: E402
from app.uscc import check_digit  # noqa: E402
from tests.fixtures.uscc_cases import PUBLIC_CASES  # noqa: E402
from tests.uscc_factory import SEED, generate_cases  # noqa: E402

ORG_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
ACTOR_ID = "staff-1001"
KEY_ID = "ac1-" + secrets.token_hex(8)
SECRET = secrets.token_hex(32)
PATH = "/api/ref/channels/apply"


def build_client() -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as seed_session:
        seed_session.add(
            ActorAccount(
                actor_id=ACTOR_ID,
                role="channel_manager",
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by="scripts/ac1_http_cases.py",
            )
        )
        seed_session.add(ActorKey(key_id=KEY_ID, actor_id=ACTOR_ID, secret_value=SECRET))
        seed_session.commit()
    app = create_app()

    def _override():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override
    return TestClient(app)


def payload(uscc: str, index: int) -> dict[str, object]:
    return {
        "name": f"虚构渠道服务社{index}",
        "partner_type": "agency",
        "uscc": uscc,
        "contact_name": "联系人甲",
        "contact_phone": "13800000000",
        "intent_note": "AC1 校验位证据：随机种子生成的申请编码",
        "license_file_key": f"licenses/ac1-{index}.pdf",
        "owner_staff_id": "staff-1001",
    }


def post_case(client: TestClient, body: dict[str, object]):
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    timestamp = int(time.time())
    nonce = secrets.token_hex(16)
    headers = {
        "Content-Type": "application/json",
        "X-Actor-Id": ACTOR_ID,
        "X-Actor-Key-Id": KEY_ID,
        "X-Actor-Timestamp": str(timestamp),
        "X-Actor-Nonce": nonce,
        "X-Actor-Signature": build_signature(
            SECRET, "POST", PATH, body_sha256(raw), timestamp, nonce
        ),
    }
    return client.post(PATH, content=raw, headers=headers)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "evidence" / "ac1-apply.log"))
    args = parser.parse_args(argv)
    cases = generate_cases(SEED)
    lines: list[str] = [
        f"seed={cases['seed']}",
        f"generated_total={cases['generated_total']}",
        f"accepted_positive={len(cases['positive'])}",
        f"rejected_negative={len(cases['negative'])}",
    ]
    detail = {row["uscc"]: row for row in cases["negative_detail"]}
    ok = True
    with build_client() as client:
        for kind, codes in (("positive", cases["positive"]), ("negative", cases["negative"])):
            for index, code in enumerate(codes, start=1):
                response = post_case(client, payload(code, index))
                expected_status = 201 if kind == "positive" else 422
                row = detail.get(code, {})
                line = (
                    f"kind={kind} uscc={code} expected_check={row['expected'] if 'expected' in row else code[17]} "
                    f"provided={row['provided'] if 'provided' in row else code[17]} position={row.get('position', '18')} "
                    f"derived_from={row.get('derived_from', '-')} rule={row.get('mutation_rule', 'none')} "
                    f"status={response.status_code} expected_status={expected_status} "
                    f"body={response.text[:180]}"
                )
                lines.append(line)
                if response.status_code != expected_status:
                    ok = False
                if kind == "negative":
                    try:
                        problem = response.json()["detail"][0]
                    except (KeyError, IndexError, ValueError):
                        ok = False
                        continue
                    if problem.get("loc", [])[-1:] != ["uscc"]:
                        ok = False
                    msg = problem.get("msg", "")
                    if row.get("mutation_rule") == "check_digit_replacement":
                        ok = ok and "check digit mismatch" in msg
                    elif row.get("mutation_rule") == "charset_outside":
                        ok = ok and "outside GB 32100-2016 charset" in msg
                    else:
                        ok = ok and "exactly 18" in msg
        for index, (code, expected) in enumerate(PUBLIC_CASES, start=1):
            response = post_case(client, payload(code, 100 + index))
            lines.append(
                f"kind=public uscc={code} expected_check={expected} "
                f"computed_check={check_digit(code[:17])} position=18 "
                f"status={response.status_code} expected_status=201 "
                f"body={response.text[:180]}"
            )
            if response.status_code != 201:
                ok = False
    lines.append(f"CHECK={'PASS' if ok else 'FAIL'}")
    text = "\n".join(lines) + "\n"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"wrote={out.name}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())