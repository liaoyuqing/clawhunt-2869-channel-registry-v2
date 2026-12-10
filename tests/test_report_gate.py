from __future__ import annotations

from app.services import channels
from app.services.reports import can_submit_report


def test_active_channel_report_is_accepted(make_channel, manager) -> None:
    channel_id = make_channel(status="active")
    response = manager.post(f"/api/ref/channels/{channel_id}/reports")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body == {"channel_id": channel_id, "status": "active", "accepted": True}


def test_pending_channel_report_is_409_not_yet_active(make_channel, manager) -> None:
    channel_id = make_channel()
    response = manager.post(f"/api/ref/channels/{channel_id}/reports")
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "CHANNEL_NOT_YET_ACTIVE"


def test_suspended_channel_report_points_at_review(make_channel, manager) -> None:
    channel_id = make_channel(status="suspended")
    response = manager.post(f"/api/ref/channels/{channel_id}/reports")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["code"] == "CHANNEL_SUSPENDED"
    assert body["resume_requires"] == "review"
    eligibility = manager.get(f"/api/ref/channels/{channel_id}/report-eligibility")
    assert eligibility.json()["reason_code"] == "CHANNEL_SUSPENDED"


def test_terminated_channel_report_is_410(make_channel, manager) -> None:
    channel_id = make_channel(status="terminated")
    response = manager.post(f"/api/ref/channels/{channel_id}/reports")
    assert response.status_code == 410, response.text
    assert response.json()["code"] == "CHANNEL_TERMINATED"


def test_unknown_status_is_fail_closed_500(session) -> None:
    gate = channels.report_gate("archived")
    assert gate.allowed is False
    assert gate.status_code == 500
    assert gate.code == "CHANNEL_STATUS_UNKNOWN"
    assert can_submit_report(session, "33333333-3333-3333-3333-333333333333") is False


def test_terminated_cannot_be_revived(make_channel, manager) -> None:
    channel_id = make_channel(status="active")
    ended = manager.post(f"/api/admin/ref/channels/{channel_id}/terminate", {"reason": "合同到期终止"})
    assert ended.status_code == 200, ended.text
    approve = manager.post(f"/api/admin/ref/channels/{channel_id}/review", {"decision": "approve", "reason": "尝试恢复已终止的渠道"})
    assert approve.status_code == 410, approve.text
    assert approve.json()["code"] == "CHANNEL_TERMINATED"
    resume = manager.post(f"/api/admin/ref/channels/{channel_id}/resume", {"reason": "核实后恢复合作关系"})
    assert resume.status_code == 410, resume.text
    assert resume.json()["code"] == "CHANNEL_TERMINATED"
