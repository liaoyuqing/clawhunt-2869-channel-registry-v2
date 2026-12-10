from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Channel, ChannelAgreement, ChannelReminder
from . import audit, owners

REMINDER_KIND = "agreement_expiry_30d"


class _LostRace(Exception):
    """Another worker changed the agreement or channel inside our savepoint."""


@dataclass
class ExpiryScanResult:
    scanned: int = 0
    reminders_created: int = 0
    suspended: int = 0
    skipped: int = 0


def _expire_channel(session: Session, channel: Channel, agreement: ChannelAgreement, today: date) -> bool:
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
    window_days: int | None = None,
) -> ExpiryScanResult:
    """Remind owners before expiry and suspend channels on the expiry day.

    Reminders are unique per (channel, kind, due_date); the suspension is a
    conditional UPDATE guarded by status='active', so a second worker racing
    on the same row gets rowcount 0 and records a skip instead of auditing a
    duplicate transition.
    """
    today = today or date.today()
    window = get_settings().reminder_window_days if window_days is None else window_days
    result = ExpiryScanResult()
    rows = session.execute(
        select(Channel, ChannelAgreement)
        .join(ChannelAgreement, ChannelAgreement.channel_id == Channel.id)
        .where(Channel.deleted_at.is_(None), ChannelAgreement.deleted_at.is_(None))
    ).all()
    for channel, agreement in rows:
        result.scanned += 1
        days_left = (agreement.valid_to - today).days
        if (
            0 <= days_left <= window
            and channel.owner_staff_id
            and owners.owner_in_org(session, channel.org_id, channel.owner_staff_id)
        ):
            already = session.scalar(
                select(ChannelReminder.id).where(
                    ChannelReminder.channel_id == channel.id,
                    ChannelReminder.kind == REMINDER_KIND,
                    ChannelReminder.due_date == agreement.valid_to,
                )
            )
            if already is None:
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
                audit.record(
                    session,
                    channel_id=channel.id,
                    action="agreement_expiry_reminder",
                    from_status=channel.status,
                    to_status=channel.status,
                    reason=f"agreement expires on {agreement.valid_to}, {days_left} day(s) left",
                    actor_id="system:expiry-scan",
                    actor_role="system",
                    org_id=channel.org_id,
                    site_id=channel.site_id,
                )
                result.reminders_created += 1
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