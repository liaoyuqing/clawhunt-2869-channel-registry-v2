from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import Channel

from .channels import ReportGate
from .channels import report_gate as _status_gate


def _as_uuid(channel_id: uuid.UUID | str) -> uuid.UUID:
    if isinstance(channel_id, uuid.UUID):
        return channel_id
    try:
        return uuid.UUID(str(channel_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("channel_id must be a UUID") from exc


# imports
#   from app.models import Channel (this module); from app.services.channels
#   import ReportGate / report_gate; caller: app.api.ref_channels
def report_gate(session: Session, channel_id: uuid.UUID | str) -> ReportGate:
    """Resolve the row first (404), then hand it to the explicit status table."""
    channel = session.get(Channel, _as_uuid(channel_id))
    if channel is None or channel.deleted_at is not None:
        return ReportGate(False, 404, "CHANNEL_NOT_FOUND", "channel not found")
    return _status_gate(channel.status)


def can_submit_report(session: Session, channel_id: uuid.UUID | str) -> bool:
    """Boolean view of the gate, kept for the eligibility endpoint and tests."""
    return report_gate(session, channel_id).allowed
