from __future__ import annotations

import argparse

from ..db import SessionLocal
from ..services.nonce import cleanup_expired_nonces


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete nonces older than 2 x signature window")
    parser.add_argument("--once", action="store_true")
    parser.parse_args()
    with SessionLocal() as session:
        removed = cleanup_expired_nonces(session)
    print(f"nonces_removed={removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
