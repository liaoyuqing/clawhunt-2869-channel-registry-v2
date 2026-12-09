from __future__ import annotations

"""Seed actors and signing keys from APP_ACTOR_KEYS; never from source code.

APP_ACTOR_KEYS is a JSON object: {"alice": "hex-secret"} or
{"alice": {"role": "channel_manager", "secret": "hex-secret"}}. The script
refuses to run when the variable is missing, so no default key can leak in.
"""

import argparse
import json
import re
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.models import ActorAccount, ActorKey  # noqa: E402

ROLES = {"channel_manager", "staff", "org_admin"}
HEX_SECRET = re.compile(r"^[0-9a-fA-F]{32,}$")


def parse_keys(raw: str | None) -> dict[str, dict[str, str]]:
    if not raw:
        raise SystemExit("APP_ACTOR_KEYS is required (JSON actor_id -> secret)")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"APP_ACTOR_KEYS is not valid JSON: {exc}") from exc
    keys: dict[str, dict[str, str]] = {}
    for actor_id, value in data.items():
        if isinstance(value, str):
            role, secret = "staff", value
        else:
            role, secret = value.get("role", "staff"), value.get("secret", "")
        if role not in ROLES:
            raise SystemExit(f"unsupported role for {actor_id}: {role}")
        if not HEX_SECRET.match(secret):
            raise SystemExit(f"secret for {actor_id} must be at least 32 hex characters")
        if set(secret.lower()) == {"0"}:
            raise SystemExit(f"secret for {actor_id} is a placeholder (all zeroes)")
        keys[actor_id] = {"role": role, "secret": secret}
    if not keys:
        raise SystemExit("APP_ACTOR_KEYS is empty")
    return keys


def seed(session: Session, keys: dict[str, dict[str, str]], org_id: uuid.UUID, site_id: uuid.UUID) -> list[str]:
    created: list[str] = []
    for actor_id, spec in keys.items():
        account = session.scalar(select(ActorAccount).where(ActorAccount.actor_id == actor_id))
        if account is None:
            account = ActorAccount(
                actor_id=actor_id, role=spec["role"], org_id=org_id, site_id=site_id,
                created_by="scripts/seed_actors.py",
            )
            session.add(account)
        key_id = uuid.uuid4().hex
        session.add(ActorKey(key_id=key_id, actor_id=actor_id, secret_value=spec["secret"]))
        created.append(f"{actor_id} key_id={key_id} role={spec['role']}")
    session.commit()
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    args = parser.parse_args(argv)
    keys = parse_keys(os.getenv("APP_ACTOR_KEYS"))
    if not args.database_url:
        raise SystemExit("DATABASE_URL is required")
    org_id = uuid.UUID(os.environ["REF_ORG_ID"])
    site_id = uuid.UUID(os.environ["REF_SITE_ID"])
    engine = create_engine(args.database_url, future=True)
    with Session(engine) as session:
        for line in seed(session, keys, org_id, site_id):
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
