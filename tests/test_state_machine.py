from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, update

from app.models import Channel, ChannelAuditLog


def test_suspend_resume_roundtrip(make_channel, manager, session) -> None:
    channel_id = make_channel(status="active")
    suspended = manager.post(
        f"/api/admin/ref/channels/{channel_id}/suspend",
        {"reason": "会员投诉待核实"},
    )
    assert suspended.status_code == 200
    assert suspended.json()["status"] == "suspended"
    resumed = manager.post(
        f"/api/admin/ref/channels/{channel_id}/resume",
        {"reason": "核实完毕，恢复合作"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "active"
    actions = session.scalars(select(ChannelAuditLog.action)).all()
    # Audit row order is not a contract: PostgreSQL may give equal timestamps.
    assert sorted(actions) == sorted(["apply", "approve", "suspend", "resume"])


def test_pending_channel_cannot_be_suspended(make_channel, manager) -> None:
    channel_id = make_channel()
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/suspend",
        {"reason": "材料未通过"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


def test_terminate_requires_reason_and_stores_settle_flag(make_channel, manager) -> None:
    channel_id = make_channel(status="active")
    missing = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"settle_after_termination": True},
    )
    assert missing.status_code == 422
    done = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"reason": "渠道方主动退出合作", "settle_after_termination": True},
    )
    assert done.status_code == 200
    body = done.json()
    assert body["status"] == "terminated"
    assert body["settle_after_termination"] is True


def test_terminated_is_final(make_channel, manager) -> None:
    channel_id = make_channel(status="terminated")
    for action in ("resume", "suspend"):
        response = manager.post(
            f"/api/admin/ref/channels/{channel_id}/{action}",
            {"reason": "尝试恢复合作"},
        )
        assert response.status_code == 410
        assert response.json()["code"] == "CHANNEL_TERMINATED"


@pytest.mark.parametrize("path", ["/suspend", "/resume", "/terminate"])
def test_reason_is_mandatory(make_channel, manager, path) -> None:
    channel_id = make_channel(status="active")
    response = manager.post(f"/api/admin/ref/channels/{channel_id}{path}", {})
    assert response.status_code == 422


def test_state_machine_suspended_to_terminated(make_channel, manager, session) -> None:
    channel_id = make_channel(status="suspended")
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"reason": "暂停期满，合作终止", "settle_after_termination": True},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "terminated"
    assert body["settle_after_termination"] is True
    session.expire_all()
    channel = session.get(Channel, uuid.UUID(channel_id))
    assert channel is not None and channel.status == "terminated"
    assert channel.terminated_at is not None
    rows = session.scalars(
        select(ChannelAuditLog).where(ChannelAuditLog.action == "terminate")
    ).all()
    assert [(row.from_status, row.to_status) for row in rows] == [
        ("suspended", "terminated")
    ]
    again = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"reason": "重复终止应被拒绝"},
    )
    assert again.status_code == 410
    assert again.json()["code"] == "CHANNEL_TERMINATED"


def test_suspended_terminate_rowcount_guard(make_channel, manager, session) -> None:
    """The conditional UPDATE must match exactly one row, else 409 (no audit)."""
    channel_id = make_channel(status="suspended")
    channel = session.get(Channel, uuid.UUID(channel_id))
    assert channel is not None and channel.status == "suspended"
    session.execute(
        update(Channel)
        .where(Channel.id == channel.id)
        .values(status="terminated")
        .execution_options(synchronize_session=False)
    )
    # The identity map still reports suspended, so terminate() attempts the
    # conditional UPDATE and gets rowcount 0 instead of a second transition.
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"reason": "竞态下重复终止"},
    )
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "conflict"
    terminations = session.scalars(
        select(ChannelAuditLog).where(ChannelAuditLog.action == "terminate")
    ).all()
    assert terminations == []


def test_pending_review_rejection_sets_rejected(make_channel, manager, session) -> None:
    channel_id = make_channel()
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "reject", "reason": "材料不齐，退回"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    audit = session.scalars(
        select(ChannelAuditLog).where(ChannelAuditLog.action == "reject")
    ).one()
    assert (audit.from_status, audit.to_status) == ("pending_review", "rejected")


def test_rejected_is_terminal(make_channel, manager) -> None:
    from app.services.channels import TERMINAL, assert_transition
    from app.services.errors import InvalidTransition

    assert "rejected" in TERMINAL
    with pytest.raises(InvalidTransition):
        assert_transition("rejected", "approve")
    channel_id = make_channel()
    rejected = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "reject", "reason": "材料不齐，退回"},
    )
    assert rejected.status_code == 200
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/resume",
        {"reason": "核实后恢复合作"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"
