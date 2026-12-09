from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import ChannelAuditLog


def record(
    session: Session,
    *,
    channel_id: uuid.UUID,
    action: str,
    from_status: str | None,
    to_status: str | None,
    reason: str,
    actor_id: str,
    actor_role: str,
    request_id: str | None = None,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
) -> ChannelAuditLog:
    entry = ChannelAuditLog(
        channel_id=channel_id,
        action=action,
        from_status=from_status,
        to_status=to_status,
        reason=reason,
        actor_id=actor_id,
        actor_role=actor_role,
        request_id=request_id,
        org_id=org_id,
        site_id=site_id,
        created_by=actor_id,
    )
    session.add(entry)
    return entry
