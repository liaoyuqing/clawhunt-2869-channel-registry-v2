from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..models import ActorNonce
from ..security import MAX_SKEW_SECONDS


def purge_expired_nonces(session: Session, now: datetime | None = None) -> int:
    """Delete nonces older than twice the signature window (default 600 s)."""
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(seconds=2 * MAX_SKEW_SECONDS)
    result = session.execute(delete(ActorNonce).where(ActorNonce.seen_at < cutoff))
    session.commit()
    return int(result.rowcount or 0)


cleanup_expired_nonces = purge_expired_nonces
