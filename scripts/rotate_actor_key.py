from __future__ import annotations

"""Rotate an actor signing key: insert a new key and retire the old ones."""

import argparse
import os
import secrets
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, select, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.models import ActorAccount, ActorKey  # noqa: E402


def rotate(session: Session, actor_id: str) -> tuple[str, str]:
    if session.scalar(select(ActorAccount).where(ActorAccount.actor_id == actor_id)) is None:
        raise SystemExit(f"unknown actor: {actor_id}")
    moment = datetime.now(timezone.utc)
    session.execute(
        update(ActorKey)
        .where(ActorKey.actor_id == actor_id, ActorKey.retired_at.is_(None))
        .values(retired_at=moment)
    )
    key_id = uuid.uuid4().hex
    secret = secrets.token_hex(32)
    session.add(ActorKey(key_id=key_id, actor_id=actor_id, secret_value=secret, created_at=moment))
    session.commit()
    return key_id, secret


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--actor", required=True)
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    args = parser.parse_args(argv)
    if not args.database_url:
        raise SystemExit("DATABASE_URL is required")
    engine = create_engine(args.database_url, future=True)
    with Session(engine) as session:
        key_id, secret = rotate(session, args.actor)
    print(f"actor={args.actor} key_id={key_id}")
    print(f"secret={secret}")
    print("store the secret in the client vault now; it is not printed again")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
