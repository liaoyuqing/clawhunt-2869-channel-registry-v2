from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActorAccount


def owner_in_org(session: Session, org_id: uuid.UUID, staff_id: str | None) -> bool:
    """True only for an active, non-deleted actor in the channel's own org."""
    if not staff_id:
        return False
    found = session.scalar(
        select(ActorAccount.id).where(
            ActorAccount.actor_id == staff_id,
            ActorAccount.org_id == org_id,
            ActorAccount.active.is_(True),
            ActorAccount.deleted_at.is_(None),
        )
    )
    return found is not None
