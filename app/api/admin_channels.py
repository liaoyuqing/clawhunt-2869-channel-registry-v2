from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import (
    AgreementUploadOut,
    ChannelListOut,
    ChannelOut,
    ChannelReviewIn,
    StatusChangeIn,
    TerminateIn,
)
from ..security import Actor, current_actor, require_channel_manager
from ..services import channels

router = APIRouter(prefix="/api/admin/ref/channels", tags=["admin-ref-channels"])

DbSession = Annotated[Session, Depends(get_db)]
ActorDep = Annotated[Actor, Depends(current_actor)]
ManagerDep = Annotated[Actor, Depends(require_channel_manager)]


@router.get("", response_model=ChannelListOut)
def list_channels(
    session: DbSession,
    actor: ActorDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    partner_type: str | None = None,
    owner_staff_id: str | None = None,
    agreement_valid_to_from: date | None = None,
    agreement_valid_to_to: date | None = None,
) -> ChannelListOut:
    items = channels.list_channels(
        session,
        status=status_filter,
        partner_type=partner_type,
        owner_staff_id=owner_staff_id,
        agreement_valid_to_from=agreement_valid_to_from,
        agreement_valid_to_to=agreement_valid_to_to,
    )
    return ChannelListOut(
        items=[ChannelOut.model_validate(item) for item in items], total=len(items)
    )


@router.post("/{channel_id}/review", response_model=ChannelOut)
def review_channel(
    channel_id: uuid.UUID, payload: ChannelReviewIn, session: DbSession, actor: ManagerDep
) -> ChannelOut:
    # ManagerDep resolves require_channel_manager before this body executes.
    # A staff or org_admin caller is rejected with 403 FORBIDDEN_ROLE, so a
    # decision can never be recorded with a non-manager actor, and the
    # reviewer id always comes from the signed ref_actor row.
    channel = channels.review(session, channel_id, payload.decision, payload.reason, actor)
    return ChannelOut.model_validate(channel)


@router.post("/{channel_id}/suspend", response_model=ChannelOut)
def suspend_channel(
    channel_id: uuid.UUID, payload: StatusChangeIn, session: DbSession, actor: ManagerDep
) -> ChannelOut:
    return ChannelOut.model_validate(
        channels.suspend(session, channel_id, payload.reason, actor)
    )


@router.post("/{channel_id}/resume", response_model=ChannelOut)
def resume_channel(
    channel_id: uuid.UUID, payload: StatusChangeIn, session: DbSession, actor: ManagerDep
) -> ChannelOut:
    return ChannelOut.model_validate(
        channels.resume(session, channel_id, payload.reason, actor)
    )


@router.post("/{channel_id}/terminate", response_model=ChannelOut)
def terminate_channel(
    channel_id: uuid.UUID, payload: TerminateIn, session: DbSession, actor: ManagerDep
) -> ChannelOut:
    return ChannelOut.model_validate(
        channels.terminate(
            session,
            channel_id,
            payload.reason,
            actor,
            payload.settle_after_termination,
            payload.agreement_version,
        )
    )


@router.put("/{channel_id}/agreement", response_model=AgreementUploadOut)
async def put_agreement(
    channel_id: uuid.UUID,
    session: DbSession,
    actor: ManagerDep,
    file: Annotated[UploadFile, File()],
    effective_from: Annotated[date, Form()],
    effective_to: Annotated[date, Form()],
) -> AgreementUploadOut:
    # ManagerDep rejects staff and org_admin before the body is parsed (403).
    agreement = channels.upsert_agreement(
        session, channel_id, await file.read(), effective_from, effective_to, actor
    )
    return AgreementUploadOut(
        channel_id=agreement.channel_id,
        effective_from=agreement.valid_from,
        effective_to=agreement.valid_to,
        storage_key=agreement.file_key,
        days_to_expiry=(agreement.valid_to - date.today()).days,
    )


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_channel(
    channel_id: uuid.UUID, session: DbSession, actor: ManagerDep
) -> None:
    channel = channels.get_channel(session, channel_id)
    channel.deleted_at = datetime.now(timezone.utc)
    session.commit()
