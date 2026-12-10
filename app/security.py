from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import parse_qsl, urlencode

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .db import get_db
from .models import ActorAccount, ActorKey, ActorNonce
from .services.errors import ForbiddenRole

ROLE_CHANNEL_MANAGER = "channel_manager"
ROLE_STAFF = "staff"

# Signed request headers, same scheme as the operator services: the secret is
# looked up per actor and key id server side; the role is read from ref_actor,
# never from the header. X-Actor-Role is accepted only to detect a forged role.
MAX_SKEW_SECONDS = 300


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str
    org_id: str
    site_id: str
    request_id: str = ""


def body_sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def canonical_query(query: str) -> str:
    """Sort query pairs by key and value so parameter order never changes the signature."""
    pairs = parse_qsl(query, keep_blank_values=True)
    return urlencode(sorted(pairs))


def build_signature(
    secret: str,
    method: str,
    path: str,
    body_sha256: str,
    timestamp: int,
    nonce: str,
    query: str = "",
) -> str:
    """HMAC-SHA256 over method, path, canonical query, body hash, timestamp and nonce."""
    message = "\n".join(
        [method.upper(), path, canonical_query(query), body_sha256, str(timestamp), nonce]
    )
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


class ReplayResponse(Exception):
    """Stored response for an idempotent retry of the same POST."""

    def __init__(self, status_code: int, body: bytes) -> None:
        self.status_code = status_code
        self.body = body


async def verify_actor_signature(
    request: Request,
    *,
    signing_secret: str,
    timestamp: int,
    nonce: str,
    provided: str,
) -> str:
    """Verify one signed request in constant time and return the body hash.

    Every mutating route reaches this function through the current_actor
    dependency, so the signature always covers method, path, canonical query,
    body hash, timestamp and nonce.
    """
    # _BodyBuffer stores the exact bytes before the form parser consumes the
    # stream; fall back to request.body() when the app runs without it.
    raw = getattr(request.state, "raw_body", None)
    if raw is None:
        raw = await request.body()
    digest = body_sha256(raw)
    expected = build_signature(
        signing_secret,
        request.method,
        request.url.path,
        digest,
        timestamp,
        nonce,
        query=request.url.query,
    )
    # Constant-time comparison: never leak signature bytes through timing.
    if not hmac.compare_digest(provided, expected):
        raise _unauthorized("SIGNATURE_MISMATCH")
    return digest


async def current_actor(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    x_actor_id: Annotated[str | None, Header(alias="X-Actor-Id")] = None,
    x_actor_key_id: Annotated[str | None, Header(alias="X-Actor-Key-Id")] = None,
    x_actor_ts: Annotated[str | None, Header(alias="X-Actor-Timestamp")] = None,
    x_actor_nonce: Annotated[str | None, Header(alias="X-Actor-Nonce")] = None,
    x_actor_sig: Annotated[str | None, Header(alias="X-Actor-Signature")] = None,
    x_actor_role: Annotated[str | None, Header(alias="X-Actor-Role")] = None,
    x_request_id: Annotated[str | None, Header(alias="X-Request-Id")] = None,
) -> Actor:
    if not all([x_actor_id, x_actor_key_id, x_actor_ts, x_actor_nonce, x_actor_sig]):
        raise _unauthorized("signed actor headers are required")
    account = session.scalar(
        select(ActorAccount).where(
            ActorAccount.actor_id == x_actor_id,
            ActorAccount.active.is_(True),
            ActorAccount.deleted_at.is_(None),
        )
    )
    if account is None:
        raise _unauthorized("unknown actor")
    key = session.scalar(
        select(ActorKey).where(
            ActorKey.key_id == x_actor_key_id,
            ActorKey.actor_id == x_actor_id,
        )
    )
    if key is None:
        raise _unauthorized("unknown actor key")
    if key.retired_at is not None:
        raise _unauthorized("KEY_RETIRED")
    try:
        timestamp = int(x_actor_ts)
    except ValueError as exc:
        raise _unauthorized("invalid actor timestamp") from exc
    now = int(time.time())
    if abs(now - timestamp) > MAX_SKEW_SECONDS:
        raise _unauthorized("actor timestamp outside the allowed window")
    body_hash = await verify_actor_signature(
        request,
        signing_secret=key.secret_value,
        timestamp=timestamp,
        nonce=x_actor_nonce,
        provided=x_actor_sig,
    )
    if x_actor_role is not None and x_actor_role != account.role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="actor role header does not match the server-side record",
        )
    request.state.replay_signature = x_actor_sig
    request.state.replay_bind = session.get_bind()
    existing = session.scalar(
        select(ActorNonce).where(
            ActorNonce.actor_id == account.actor_id,
            ActorNonce.nonce == x_actor_nonce,
        )
    )
    if existing is not None:
        if existing.body_hash != body_hash:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="REPLAYED_SIGNATURE")
        if existing.response_status is not None and existing.response_body is not None:
            raise ReplayResponse(existing.response_status, existing.response_body.encode())
        if existing.response_status is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"REPLAYED_SIGNATURE replayed_status={existing.response_status}",
            )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="REPLAYED_SIGNATURE")
    inserted = session.execute(
        text(
            "INSERT INTO ref_actor_nonce (signature, actor_id, nonce, body_hash, seen_at) "
            "VALUES (:signature, :actor_id, :nonce, :body_hash, :seen_at) "
            "ON CONFLICT (actor_id, nonce) DO NOTHING"
        ),
        {
            "signature": x_actor_sig,
            "actor_id": account.actor_id,
            "nonce": x_actor_nonce,
            "body_hash": body_hash,
            "seen_at": datetime.now(timezone.utc),
        },
    )
    if inserted.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="REPLAYED_SIGNATURE",
        )
    session.commit()
    return Actor(
        user_id=account.actor_id,
        role=account.role,
        org_id=str(account.org_id),
        site_id=str(account.site_id),
        request_id=x_request_id or "",
    )


def require_role(role: str):
    def _dep(actor: Annotated[Actor, Depends(current_actor)]) -> Actor:
        if actor.role != role:
            raise ForbiddenRole(role)
        return actor

    return _dep


require_channel_manager = require_role(ROLE_CHANNEL_MANAGER)
