from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import CanSubmitReportOut, ChannelApplyIn, ChannelOut
from ..security import Actor, current_actor
from ..services import channels, reports
from ..services.errors import UsccInvalid
from ..uscc import UsccError, validate_uscc

router = APIRouter(prefix="/api/ref/channels", tags=["ref-channels"])

DbSession = Annotated[Session, Depends(get_db)]
ActorDep = Annotated[Actor, Depends(current_actor)]


@router.post("/apply", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def apply_channel(payload: ChannelApplyIn, session: DbSession, actor: ActorDep) -> ChannelOut:
    # Strict 18-position check at the edge: no strip, no case folding. The
    # request value is persisted exactly as sent, so an illegal spelling is
    # rejected instead of being normalised into a different subject.
    try:
        validate_uscc(payload.uscc)
    except UsccError as exc:
        raise UsccInvalid(str(exc), code=exc.code, index=exc.index) from exc
    channel = channels.create_application(session, payload, actor)
    return ChannelOut.model_validate(channel)


@router.get("/{channel_id}/report-eligibility", response_model=CanSubmitReportOut)
def report_eligibility(
    channel_id: uuid.UUID, session: DbSession, actor: ActorDep
) -> CanSubmitReportOut:
    channel = channels.get_channel(session, channel_id)
    return CanSubmitReportOut(
        channel_id=channel.id,
        status=channel.status,
        can_submit_report=reports.can_submit_report(session, channel.id),
    )
