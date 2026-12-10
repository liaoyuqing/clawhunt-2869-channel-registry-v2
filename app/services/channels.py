from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Channel, ChannelAgreement, ChannelQualificationReview
from ..schemas import ChannelApplyIn
from ..security import Actor
from . import audit, owners, uploads
from .errors import (
    AgreementRangeInvalid,
    ChannelTerminated,
    Conflict,
    DuplicateUscc,
    InvalidTransition,
    NotFound,
    OwnerStaffNotInOrg,
)

TRANSITIONS: dict[tuple[str, str], str] = {
    ("pending_review", "approve"): "active",
    ("pending_review", "reject"): "rejected",
    ("active", "suspend"): "suspended",
    ("suspended", "resume"): "active",
    ("active", "terminate"): "terminated",
    ("suspended", "terminate"): "terminated",
}
TERMINAL: frozenset[str] = frozenset({"rejected", "terminated"})


def assert_transition(status: str, action: str) -> str:
    """Return the next status; terminated rows are final at 410, rejected at 409."""
    if status == "terminated":
        raise ChannelTerminated(f"channel {status} is final: action {action} is rejected")
    if status in TERMINAL:
        raise InvalidTransition(f"status {status} is terminal")
    target = TRANSITIONS.get((status, action))
    if target is None:
        raise InvalidTransition(f"action {action} is not allowed for status {status}")
    return target


@dataclass(frozen=True)
class ReportGate:
    """One row of the explicit report-admission table; allowed is the only positive."""

    allowed: bool
    status_code: int = 200
    code: str = "OK"
    detail: str = "channel is active"
    extra: tuple[tuple[str, str], ...] = ()


SUBMIT_GATES: dict[str, ReportGate] = {
    "active": ReportGate(True),
    "pending_review": ReportGate(False, 409, "CHANNEL_NOT_YET_ACTIVE"),
    "rejected": ReportGate(False, 409, "CHANNEL_NOT_YET_ACTIVE"),
    "suspended": ReportGate(
        False, 409, "CHANNEL_SUSPENDED", "channel is suspended", (("resume_requires", "review"),)
    ),
    "terminated": ReportGate(False, 410, "CHANNEL_TERMINATED"),
}
UNKNOWN_GATE = ReportGate(False, 500, "CHANNEL_STATUS_UNKNOWN")


def report_gate(status: str) -> ReportGate:
    """Fail closed: an unmapped status is a server fault, never an allow."""
    return SUBMIT_GATES.get(status, UNKNOWN_GATE)


def can_submit_report(status: str) -> bool:
    """AC4: only an active channel may file a report."""
    return report_gate(status).allowed


class _LostRace(Exception):
    """Raised inside a savepoint when another writer changed the row first."""


def _scope(actor: Actor) -> tuple[uuid.UUID, uuid.UUID]:
    settings = get_settings()
    org = uuid.UUID(actor.org_id) if actor.org_id else settings.org_id
    site = uuid.UUID(actor.site_id) if actor.site_id else settings.site_id
    return org, site


def get_channel(session: Session, channel_id: uuid.UUID) -> Channel:
    channel = session.get(Channel, channel_id)
    if channel is None or channel.deleted_at is not None:
        raise NotFound("channel not found")
    return channel


def _unique_channel_no(session: Session) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    for _ in range(5):
        candidate = f"CH-{stamp}-{uuid.uuid4().hex[:6].upper()}"
        exists = session.scalar(select(func.count()).select_from(Channel).where(Channel.channel_no == candidate))
        if not exists:
            return candidate
    raise Conflict("could not allocate a channel number")


def create_application(session: Session, payload: ChannelApplyIn, actor: Actor) -> Channel:
    duplicate = session.scalar(
        select(func.count())
        .select_from(Channel)
        .where(Channel.uscc == payload.uscc, Channel.deleted_at.is_(None))
    )
    if duplicate:
        raise DuplicateUscc("a channel with this USCC already exists")
    org, site = _scope(actor)
    if payload.owner_staff_id and not owners.owner_in_org(session, org, payload.owner_staff_id):
        raise OwnerStaffNotInOrg(
            "owner_staff_id must be an active staff member of the same org"
        )
    channel = Channel(
        channel_no=_unique_channel_no(session),
        name=payload.name,
        partner_type=payload.partner_type,
        uscc=payload.uscc,
        contact_name=payload.contact_name,
        contact_phone=payload.contact_phone,
        intent_note=payload.intent_note,
        license_file_key=payload.license_file_key,
        status="pending_review",
        owner_staff_id=payload.owner_staff_id,
        org_id=org,
        site_id=site,
        created_by=actor.user_id,
    )
    session.add(channel)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if "uscc" not in str(exc.orig).lower():
            raise Conflict("could not persist the channel") from exc
        raise DuplicateUscc("a channel with this USCC already exists") from exc
    audit.record(
        session,
        channel_id=channel.id,
        action="apply",
        from_status=None,
        to_status="pending_review",
        reason="channel application submitted",
        actor_id=actor.user_id,
        actor_role=actor.role,
        request_id=actor.request_id,
        org_id=org,
        site_id=site,
    )
    session.commit()
    session.refresh(channel)
    return channel


def list_channels(
    session: Session,
    *,
    status: str | None = None,
    partner_type: str | None = None,
    owner_staff_id: str | None = None,
    agreement_valid_to_from: date | None = None,
    agreement_valid_to_to: date | None = None,
) -> list[Channel]:
    stmt = select(Channel).where(Channel.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Channel.status == status)
    if partner_type:
        stmt = stmt.where(Channel.partner_type == partner_type)
    if owner_staff_id:
        stmt = stmt.where(Channel.owner_staff_id == owner_staff_id)
    if agreement_valid_to_from or agreement_valid_to_to:
        stmt = stmt.join(ChannelAgreement, ChannelAgreement.channel_id == Channel.id)
        if agreement_valid_to_from:
            stmt = stmt.where(ChannelAgreement.valid_to >= agreement_valid_to_from)
        if agreement_valid_to_to:
            stmt = stmt.where(ChannelAgreement.valid_to <= agreement_valid_to_to)
    stmt = stmt.order_by(Channel.created_at.desc(), Channel.id)
    return list(session.scalars(stmt).unique())


def _apply_transition(
    session: Session,
    channel: Channel,
    action: str,
    reason: str,
    actor: Actor,
    *,
    settle_after_termination: bool | None = None,
) -> Channel:
    new_status = assert_transition(channel.status, action)
    previous = channel.status
    channel.status = new_status
    if new_status == "terminated":
        channel.terminated_at = datetime.now(timezone.utc)
        channel.settle_after_termination = bool(settle_after_termination)
    audit.record(
        session,
        channel_id=channel.id,
        action=action,
        from_status=previous,
        to_status=new_status,
        reason=reason,
        actor_id=actor.user_id,
        actor_role=actor.role,
        request_id=actor.request_id,
        org_id=channel.org_id,
        site_id=channel.site_id,
    )
    session.commit()
    session.refresh(channel)
    return channel


def review(
    session: Session,
    channel_id: uuid.UUID,
    decision: str,
    reason: str,
    actor: Actor,
) -> Channel:
    channel = get_channel(session, channel_id)
    action = "approve" if decision == "approve" else "reject"
    rounds = session.scalar(
        select(func.count())
        .select_from(ChannelQualificationReview)
        .where(ChannelQualificationReview.channel_id == channel.id)
    )
    qualification = ChannelQualificationReview(
        channel_id=channel.id,
        review_round=int(rounds or 0) + 1,
        decision=decision,
        reason=reason,
        reviewer_id=actor.user_id,
        license_file_key=channel.license_file_key,
        org_id=channel.org_id,
        site_id=channel.site_id,
        created_by=actor.user_id,
    )
    session.add(qualification)
    return _apply_transition(session, channel, action, reason, actor)


def suspend(session: Session, channel_id: uuid.UUID, reason: str, actor: Actor) -> Channel:
    return _apply_transition(session, get_channel(session, channel_id), "suspend", reason, actor)


def resume(session: Session, channel_id: uuid.UUID, reason: str, actor: Actor) -> Channel:
    return _apply_transition(session, get_channel(session, channel_id), "resume", reason, actor)


def terminate(
    session: Session,
    channel_id: uuid.UUID,
    reason: str,
    actor: Actor,
    settle_after_termination: bool,
    agreement_version: int | None = None,
) -> Channel:
    channel = get_channel(session, channel_id)
    assert_transition(channel.status, "terminate")
    previous = channel.status
    agreement = session.scalar(
        select(ChannelAgreement).where(
            ChannelAgreement.channel_id == channel.id,
            ChannelAgreement.deleted_at.is_(None),
        )
    )
    if agreement_version is not None and agreement is None:
        raise Conflict("STALE_VERSION")
    expected = agreement_version if agreement_version is not None else (
        agreement.version if agreement is not None else None
    )
    try:
        with session.begin_nested():
            if agreement is not None:
                changed = session.execute(
                    update(ChannelAgreement)
                    .where(
                        ChannelAgreement.id == agreement.id,
                        ChannelAgreement.version == expected,
                    )
                    .values(version=ChannelAgreement.version + 1)
                    .execution_options(synchronize_session=False)
                )
                if changed.rowcount != 1:
                    raise _LostRace
            changed_channel = session.execute(
                update(Channel)
                .where(
                    Channel.id == channel.id,
                    Channel.status == previous,
                    Channel.deleted_at.is_(None),
                )
                .values(
                    status="terminated",
                    terminated_at=datetime.now(timezone.utc),
                    settle_after_termination=bool(settle_after_termination),
                )
                .execution_options(synchronize_session=False)
            )
            if changed_channel.rowcount != 1:
                raise _LostRace
    except _LostRace as exc:
        raise Conflict("STALE_VERSION") from exc
    session.expire(channel)
    audit.record(
        session,
        channel_id=channel.id,
        action="terminate",
        from_status=previous,
        to_status="terminated",
        reason=reason,
        actor_id=actor.user_id,
        actor_role=actor.role,
        request_id=actor.request_id,
        org_id=channel.org_id,
        site_id=channel.site_id,
    )
    session.commit()
    session.refresh(channel)
    return channel


def upsert_agreement(
    session: Session,
    channel_id: uuid.UUID,
    data: bytes,
    effective_from: date,
    effective_to: date,
    actor: Actor,
) -> ChannelAgreement:
    """Store the signed agreement PDF and its validity window (one row per channel).

    The window must be strictly increasing. The file passes the same
    magic-number whitelist as every upload and is accepted only as a PDF;
    the generated key is checked before the path is resolved. Every accepted
    call bumps the row version and writes one agreement_updated audit event,
    so terminate can still detect a stale version.
    """
    channel = get_channel(session, channel_id)
    if channel.status == "terminated":
        raise ChannelTerminated("a terminated channel cannot sign a new agreement")
    if effective_to <= effective_from:
        raise AgreementRangeInvalid("effective_to must be later than effective_from")
    stored = uploads.store_agreement_upload(channel, data)
    agreement = session.scalar(
        select(ChannelAgreement).where(
            ChannelAgreement.channel_id == channel.id,
            ChannelAgreement.deleted_at.is_(None),
        )
    )
    if agreement is None:
        agreement = ChannelAgreement(
            channel_id=channel.id,
            org_id=channel.org_id,
            site_id=channel.site_id,
            created_by=actor.user_id,
        )
        session.add(agreement)
    agreement.file_key = str(stored["storage_key"])
    agreement.valid_from = effective_from
    agreement.valid_to = effective_to
    agreement.signed_on = date.today()
    agreement.version = 1 if agreement.version is None else agreement.version + 1
    audit.record(
        session,
        channel_id=channel.id,
        action="agreement_updated",
        from_status=channel.status,
        to_status=channel.status,
        reason=f"agreement {effective_from}..{effective_to}",
        actor_id=actor.user_id,
        actor_role=actor.role,
        request_id=actor.request_id,
        org_id=channel.org_id,
        site_id=channel.site_id,
    )
    session.commit()
    session.refresh(agreement)
    return agreement
