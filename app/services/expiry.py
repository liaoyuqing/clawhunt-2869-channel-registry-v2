from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Channel, ChannelAgreement, ChannelReminder
from . import audit, owners

REMINDER_KIND = "expiry_30d"
REMINDER_DAYS = 30


class _LostRace(Exception):
    """Another worker changed the agreement or channel inside our savepoint."""


@dataclass
class ExpiryScanResult:
    scanned: int = 0
    reminders_created: int = 0
    suspended: int = 0
    skipped: int = 0


def run_reminders(session: Session, today: date | None = None) -> int:
    """Create one expiry_30d reminder exactly 30 days before valid_to.

    The pass commits on its own, so a reminder survives a caller rollback;
    rerunning it is safe because (channel_id, kind, due_date) is unique and
    an existing row is skipped before insert.
    """
    today = today or date.today()
    due = today + timedelta(days=REMINDER_DAYS)
    rows = session.execute(
        select(Channel, ChannelAgreement)
        .join(ChannelAgreement, ChannelAgreement.channel_id == Channel.id)
        .where(
            Channel.status == "active",
            Channel.deleted_at.is_(None),
            ChannelAgreement.deleted_at.is_(None),
            ChannelAgreement.valid_to == due,
        )
    ).all()
    created = 0
    for channel, agreement in rows:
        if not channel.owner_staff_id:
            continue
        if not owners.owner_in_org(session, channel.org_id, channel.owner_staff_id):
            continue
        exists = session.scalar(
            select(ChannelReminder.id).where(
                ChannelReminder.channel_id == channel.id,
                ChannelReminder.kind == REMINDER_KIND,
                ChannelReminder.due_date == agreement.valid_to,
            )
        )
        if exists is not None:
            continue
        session.add(
            ChannelReminder(
                channel_id=channel.id,
                staff_id=channel.owner_staff_id,
                kind=REMINDER_KIND,
                due_date=agreement.valid_to,
                sent_on=today,
                org_id=channel.org_id,
                site_id=channel.site_id,
                created_by="system:expiry-scan",
            )
        )
        created += 1
    session.commit()
    return created


def _expire_channel(
    session: Session, channel: Channel, agreement: ChannelAgreement, today: date
) -> bool:
    """Conditional updates: only the writer with the current agreement version wins."""
    try:
        with session.begin_nested():
            changed_agreement = session.execute(
                update(ChannelAgreement)
                .where(
                    ChannelAgreement.id == agreement.id,
                    ChannelAgreement.version == agreement.version,
                )
                .values(version=ChannelAgreement.version + 1)
                .execution_options(synchronize_session=False)
            )
            if changed_agreement.rowcount != 1:
                raise _LostRace
            changed = session.execute(
                update(Channel)
                .where(
                    Channel.id == channel.id,
                    Channel.status == "active",
                    Channel.deleted_at.is_(None),
                )
                .values(status="suspended")
                .execution_options(synchronize_session=False)
            )
            if changed.rowcount != 1:
                raise _LostRace
    except _LostRace:
        return False
    session.expire(channel)
    audit.record(
        session,
        channel_id=channel.id,
        action="agreement_expired_suspend",
        from_status="active",
        to_status="suspended",
        reason=f"agreement expired on {agreement.valid_to}",
        actor_id="system:expiry-scan",
        actor_role="system",
        org_id=channel.org_id,
        site_id=channel.site_id,
    )
    return True


def scan_agreement_expiry(
    session: Session,
    today: date | None = None,
) -> ExpiryScanResult:
    """Run the 30-day reminder pass, then suspend every expired agreement."""
    today = today or date.today()
    result = ExpiryScanResult()
    result.reminders_created = run_reminders(session, today)
    rows = session.execute(
        select(Channel, ChannelAgreement)
        .join(ChannelAgreement, ChannelAgreement.channel_id == Channel.id)
        .where(Channel.deleted_at.is_(None), ChannelAgreement.deleted_at.is_(None))
    ).all()
    for channel, agreement in rows:
        result.scanned += 1
        if agreement.valid_to <= today:
            if channel.status != "active":
                result.skipped += 1
                continue
            if _expire_channel(session, channel, agreement, today):
                result.suspended += 1
            else:
                result.skipped += 1
    session.commit()
    return result
