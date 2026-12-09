from __future__ import annotations

import argparse
import time
from dataclasses import asdict

from sqlalchemy.orm import Session

from ..db import get_engine
from ..services.expiry import scan_agreement_expiry


def run_once() -> dict[str, int]:
    engine = get_engine()
    with Session(engine) as session:
        result = scan_agreement_expiry(session)
    return asdict(result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Agreement expiry scan")
    parser.add_argument("--once", action="store_true", help="run a single scan and exit")
    parser.add_argument("--interval", type=int, default=3600, help="seconds between scans")
    args = parser.parse_args()
    while True:
        print(run_once(), flush=True)
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
