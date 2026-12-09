from __future__ import annotations

"""Delete nonces that fell outside twice the signature window."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.services.nonce import purge_expired_nonces  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    args = parser.parse_args(argv)
    if not args.database_url:
        raise SystemExit("DATABASE_URL is required")
    engine = create_engine(args.database_url, future=True)
    with Session(engine) as session:
        removed = purge_expired_nonces(session)
    print(f"nonces_removed={removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
