from __future__ import annotations

"""Print the signed headers for one request, plus a copy-paste curl line.

Reads the secret from APP_ACTOR_SECRET (never from argv in shared shells):
  APP_ACTOR_SECRET=... python scripts/sign_request.py --actor alice --key-id K \
      --method POST --path /api/ref/channels/apply --body '{"name":"x"}'
"""

import argparse
import os
import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.security import body_sha256, build_signature  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--actor", required=True)
    parser.add_argument("--key-id", default=os.getenv("APP_ACTOR_KEY_ID", ""))
    parser.add_argument("--secret", default=os.getenv("APP_ACTOR_SECRET", ""))
    parser.add_argument("--method", default="POST")
    parser.add_argument("--path", required=True)
    parser.add_argument("--query", default="")
    parser.add_argument("--body", default="")
    parser.add_argument("--timestamp", type=int, default=0)
    parser.add_argument("--nonce", default="")
    args = parser.parse_args(argv)
    if not args.key_id:
        raise SystemExit("--key-id or APP_ACTOR_KEY_ID is required")
    if not args.secret:
        raise SystemExit("--secret or APP_ACTOR_SECRET is required")
    timestamp = args.timestamp or int(time.time())
    nonce = args.nonce or secrets.token_hex(16)
    raw = args.body.encode("utf-8")
    signature = build_signature(
        args.secret, args.method, args.path, body_sha256(raw), timestamp, nonce, query=args.query
    )
    headers = {
        "X-Actor-Id": args.actor,
        "X-Actor-Key-Id": args.key_id,
        "X-Actor-Timestamp": str(timestamp),
        "X-Actor-Nonce": nonce,
        "X-Actor-Signature": signature,
    }
    for name, value in headers.items():
        print(f"{name}: {value}")
    print("---")
    parts = " ".join(f"-H '{k}: {v}'" for k, v in headers.items())
    print(f"curl -X {args.method.upper()} \"$APP_BASE{args.path}\" {parts} -H 'Content-Type: application/json' --data '{args.body}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
