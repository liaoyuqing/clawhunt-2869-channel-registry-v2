from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import Channel

from .channels import can_submit_report as _can_submit_status


def _as_uuid(channel_id: uuid.UUID | str) -> uuid.UUID:
    if isinstance(channel_id, uuid.UUID):
        return channel_id
    try:
        return uuid.UUID(str(channel_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("channel_id must be a UUID") from exc


# imports
#   from app.models import Channel (this module); caller:
#   from app.services.reports import can_submit_report
def can_submit_report(session: Session, channel_id: uuid.UUID | str) -> bool:
    """A referral report may only be filed by an active channel.

    Suspended and terminated channels are rejected; so are applications that
    were never approved (pending_review / rejected) and soft-deleted rows.
    """
    channel = session.get(Channel, _as_uuid(channel_id))
    if channel is None or channel.deleted_at is not None:
        return False
    return _can_submit_status(channel.status)
