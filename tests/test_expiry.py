from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select, update

from app.models import Channel, ChannelAgreement, ChannelAuditLog, ChannelReminder
from app.services.expiry import scan_agreement_expiry


def test_expiry_day_scan_suspends_channel(make_channel, session) -> None:
    today = date(2026, 12, 9)
    channel_id = make_channel(status="active", valid_to=today)
    result = scan_agreement_expiry(session, today=today)
    assert result.suspended == 1
    assert result.skipped == 0
    session.expire_all()
    channel = session.get(Channel, uuid.UUID(channel_id))
    assert channel is not None and channel.status == "suspended"
    agreement = session.scalars(select(ChannelAgreement)).one()
    assert agreement.version == 2
    actions = session.scalars(select(ChannelAuditLog.action)).all()
    assert "agreement_expired_suspend" in actions


def test_scan_is_idempotent_on_the_same_day(make_channel, session) -> None:
    today = date(2026, 12, 9)
    make_channel(status="active", valid_to=today)
    assert scan_agreement_expiry(session, today=today).suspended == 1
    second = scan_agreement_expiry(session, today=today)
    assert second.suspended == 0
    assert second.skipped == 1


def test_stale_writer_loses_the_conditional_update(make_channel, session) -> None:
    """A worker that still sees status=active must not audit a second transition."""
    today = date(2026, 12, 9)
    channel_id = make_channel(status="active", valid_to=today)
    channel = session.get(Channel, uuid.UUID(channel_id))
    assert channel is not None and channel.status == "active"
    session.execute(
        update(Channel)
        .where(Channel.id == channel.id)
        .values(status="suspended")
        .execution_options(synchronize_session=False)
    )
    # identity map still holds the stale 'active' value, so the scan attempts
    # the UPDATE and gets rowcount 0 instead of committing a second audit row
    result = scan_agreement_expiry(session, today=today)
    assert result.suspended == 0
    assert result.skipped == 1
    session.expire_all()
    assert session.get(Channel, uuid.UUID(channel_id)).status == "suspended"
    assert session.scalars(select(ChannelAgreement)).one().version == 1
    suspends = session.scalars(
        select(ChannelAuditLog.action).where(ChannelAuditLog.action == "agreement_expired_suspend")
    ).all()
    assert suspends == []


def test_thirty_day_window_creates_owner_reminder(make_channel, session) -> None:
    today = date(2026, 12, 9)
    channel_id = make_channel(status="active", valid_to=today + timedelta(days=30))
    result = scan_agreement_expiry(session, today=today)
    assert result.reminders_created == 1
    assert result.suspended == 0
    reminder = session.scalars(select(ChannelReminder)).one()
    assert reminder.staff_id == "staff-1001"
    assert reminder.kind == "agreement_expiry_30d"
    assert reminder.due_date == today + timedelta(days=30)
    session.expire_all()
    assert session.get(Channel, uuid.UUID(channel_id)).status == "active"
    again = scan_agreement_expiry(session, today=today)
    assert again.reminders_created == 0
    assert session.scalar(select(func.count()).select_from(ChannelReminder)) == 1


def test_reminder_not_sent_outside_window(make_channel, session) -> None:
    today = date(2026, 12, 9)
    make_channel(status="active", valid_to=today + timedelta(days=31))
    assert scan_agreement_expiry(session, today=today).reminders_created == 0


def test_suspended_channel_is_not_counted_twice(make_channel, session) -> None:
    today = date(2026, 12, 9)
    make_channel(status="suspended", valid_to=today)
    result = scan_agreement_expiry(session, today=today)
    assert result.suspended == 0
    assert result.skipped == 1


def _run_worker(monkeypatch, session) -> dict[str, int]:
    from app.tasks import expiry_worker

    class _Ctx:
        def __enter__(self):
            return session

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(expiry_worker, "get_engine", lambda: None)
    monkeypatch.setattr(expiry_worker, "Session", lambda engine: _Ctx())
    return expiry_worker.run_once()


def test_worker_entry_point_returns_counts(monkeypatch, session) -> None:
    assert _run_worker(monkeypatch, session) == {
        "scanned": 0,
        "reminders_created": 0,
        "suspended": 0,
        "skipped": 0,
    }


def test_expiry_job_marks_suspended_on_expiry_day(make_channel, session, monkeypatch) -> None:
    channel_id = make_channel(status="active", valid_to=date.today())
    result = _run_worker(monkeypatch, session)
    assert result["scanned"] == 1
    assert result["suspended"] == 1
    session.expire_all()
    channel = session.get(Channel, uuid.UUID(channel_id))
    assert channel is not None and channel.status == "suspended"
    actions = session.scalars(select(ChannelAuditLog.action)).all()
    assert "agreement_expired_suspend" in actions


def test_reminder_30_days_before_expiry_creates_notification(
    make_channel, session, monkeypatch
) -> None:
    due = date.today() + timedelta(days=30)
    channel_id = make_channel(status="active", valid_to=due)
    first = _run_worker(monkeypatch, session)
    assert first["reminders_created"] == 1
    assert first["suspended"] == 0
    reminder = session.scalars(select(ChannelReminder)).one()
    assert reminder.kind == "agreement_expiry_30d"
    assert reminder.due_date == due
    assert reminder.staff_id == "staff-1001"
    assert uuid.UUID(channel_id) == reminder.channel_id
    second = _run_worker(monkeypatch, session)
    assert second["reminders_created"] == 0
    assert session.scalar(select(func.count()).select_from(ChannelReminder)) == 1
    session.expire_all()
    assert session.get(Channel, uuid.UUID(channel_id)).status == "active"

def test_expiry_suspends_on_valid_to_day(make_channel, session, monkeypatch) -> None:
    channel_id = make_channel(status="active", valid_to=date.today())
    result = _run_worker(monkeypatch, session)
    assert result["suspended"] == 1
    session.expire_all()
    assert session.get(Channel, uuid.UUID(channel_id)).status == "suspended"


def test_expiry_not_suspended_one_day_before(make_channel, session, monkeypatch) -> None:
    channel_id = make_channel(status="active", valid_to=date.today() + timedelta(days=1))
    result = _run_worker(monkeypatch, session)
    assert result["suspended"] == 0
    session.expire_all()
    assert session.get(Channel, uuid.UUID(channel_id)).status == "active"


def test_expiry_already_suspended_is_idempotent(make_channel, session, monkeypatch) -> None:
    make_channel(status="active", valid_to=date.today())
    assert _run_worker(monkeypatch, session)["suspended"] == 1
    second = _run_worker(monkeypatch, session)
    assert second["suspended"] == 0 and second["skipped"] == 1
    suspends = session.scalars(
        select(ChannelAuditLog.action).where(ChannelAuditLog.action == "agreement_expired_suspend")
    ).all()
    assert len(suspends) == 1
