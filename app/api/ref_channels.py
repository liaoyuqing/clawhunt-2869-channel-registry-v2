from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import (
    CanSubmitReportOut,
    ChannelApplyIn,
    ChannelOut,
    LicenseUploadOut,
    ReportAcceptedOut,
)
from ..security import Actor, current_actor
from ..services import channels, reports, uploads
from ..services.errors import ReportRejected, UploadTooLarge, UsccInvalid
from ..uscc import UsccError, validate_uscc

router = APIRouter(prefix="/api/ref/channels", tags=["ref-channels"])

DbSession = Annotated[Session, Depends(get_db)]
ActorDep = Annotated[Actor, Depends(current_actor)]


@router.post("/apply", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def create_channel(payload: ChannelApplyIn, session: DbSession, actor: ActorDep) -> ChannelOut:
    # Canonical form at the edge: trim surrounding blanks, fold to upper case,
    # then validate. The canonical value is stored, so one subject has one row
    # no matter how the caller spells the 18 characters.
    canonical = payload.uscc.strip().upper()
    try:
        validate_uscc(canonical)
    except UsccError as exc:
        raise UsccInvalid(str(exc), code=exc.code, index=exc.index) from exc
    channel = channels.create_application(
        session, payload.model_copy(update={"uscc": canonical}), actor
    )
    return ChannelOut.model_validate(channel)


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
    gate = reports.report_gate(session, channel.id)
    return CanSubmitReportOut(
        channel_id=channel.id,
        status=channel.status,
        can_submit_report=gate.allowed,
        reason_code=None if gate.allowed else gate.code,
    )


@router.post(
    "/{channel_id}/reports", response_model=ReportAcceptedOut, status_code=status.HTTP_201_CREATED
)
def submit_report(
    channel_id: uuid.UUID, session: DbSession, actor: ActorDep
) -> ReportAcceptedOut:
    # The gate table decides the refusal status: 409 not-yet-active / suspended,
    # 410 terminated, 500 unknown; only an active channel gets a 201.
    channel = channels.get_channel(session, channel_id)
    gate = reports.report_gate(session, channel.id)
    if not gate.allowed:
        raise ReportRejected(gate)
    return ReportAcceptedOut(channel_id=channel.id, status=channel.status, accepted=True)
