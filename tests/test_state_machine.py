from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import ChannelAuditLog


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
        assert response.status_code == 409


@pytest.mark.parametrize("path", ["/suspend", "/resume", "/terminate"])
def test_reason_is_mandatory(make_channel, manager, path) -> None:
    channel_id = make_channel(status="active")
    response = manager.post(f"/api/admin/ref/channels/{channel_id}{path}", {})
    assert response.status_code == 422
