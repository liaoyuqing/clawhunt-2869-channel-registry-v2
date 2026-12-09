from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import CanSubmitReportOut, ChannelApplyIn, ChannelOut, LicenseUploadOut
from ..security import Actor, current_actor
from ..services import channels, reports, uploads
from ..services.errors import UploadTooLarge, UsccInvalid
from ..uscc import UsccError, validate_uscc

router = APIRouter(prefix="/api/ref/channels", tags=["ref-channels"])

DbSession = Annotated[Session, Depends(get_db)]
ActorDep = Annotated[Actor, Depends(current_actor)]


@router.post("", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def create_channel(payload: ChannelApplyIn, session: DbSession, actor: ActorDep) -> ChannelOut:
    # Strict 18-position check at the edge: no strip, no case folding. The
    # request value is persisted exactly as sent, so an illegal spelling is
    # rejected instead of being normalised into a different subject.
    try:
        validate_uscc(payload.uscc)
    except UsccError as exc:
        raise UsccInvalid(str(exc), code=exc.code, index=exc.index) from exc
    channel = channels.create_application(session, payload, actor)
    return ChannelOut.model_validate(channel)


@router.post("/apply", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def apply_channel(payload: ChannelApplyIn, session: DbSession, actor: ActorDep) -> ChannelOut:
    """Alias kept for the original AC1 path."""
    return create_channel(payload, session, actor)


@router.post("/{channel_id}/license-file", response_model=LicenseUploadOut)
async def upload_license_file(
    channel_id: uuid.UUID,
    request: Request,
    session: DbSession,
    actor: ActorDep,
) -> LicenseUploadOut:
    # Reject oversize uploads from the declared length before reading the body.
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > uploads.MAX_UPLOAD_BYTES:
        raise UploadTooLarge("licence file exceeds the 10 MiB limit")
    data = await request.body()
    channel = channels.get_channel(session, channel_id)
    return LicenseUploadOut(**uploads.store_license_upload(session, channel, data))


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
