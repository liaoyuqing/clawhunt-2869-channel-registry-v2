from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import ChannelAuditLog, ChannelQualificationReview


@pytest.mark.parametrize(
    "path,payload",
    [
        ("/review", {"decision": "approve", "reason": "资质材料齐全，同意接入"}),
        ("/suspend", {"reason": "合作协议到期，暂停报备"}),
        ("/resume", {"reason": "续签完成，恢复合作"}),
        ("/terminate", {"reason": "合作终止", "settle_after_termination": False}),
    ],
)
@pytest.mark.parametrize("role_fixture", ["staff", "org_admin"])
def test_non_manager_cannot_change_status(
    request, client, make_channel, role_fixture, path, payload
) -> None:
    actor = request.getfixturevalue(role_fixture)
    channel_id = make_channel()
    response = actor.post(f"/api/admin/ref/channels/{channel_id}{path}", payload)
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "role channel_manager is required"
    assert response.json()["code"] == "FORBIDDEN_ROLE"


def test_non_manager_cannot_put_agreement(client, make_channel, staff) -> None:
    channel_id = make_channel(status="active")
    response = staff.put(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        {
            "file_key": "agreements/demo-2026.pdf",
            "valid_from": "2026-01-01",
            "valid_to": "2026-12-31",
        },
    )
    assert response.status_code == 403


def test_manager_approve_moves_to_active_and_records_qualification(
    make_channel, manager, session
) -> None:
    channel_id = make_channel()
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "营业执照与信用代码核验通过"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "active"
    rounds = session.scalar(select(func.count()).select_from(ChannelQualificationReview))
    assert rounds == 1
    record = session.scalars(select(ChannelQualificationReview)).one()
    assert record.decision == "approve"
    assert record.reviewer_id == "staff-1001"
    audit = session.scalars(
        select(ChannelAuditLog).where(ChannelAuditLog.action == "approve")
    ).one()
    assert audit.action == "approve"
    assert (audit.from_status, audit.to_status) == ("pending_review", "active")
    assert audit.actor_id == "staff-1001"
    assert audit.request_id and audit.request_id.startswith("req-")


def test_reject_moves_to_rejected_and_blocks_second_review(make_channel, manager) -> None:
    channel_id = make_channel()
    first = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "reject", "reason": "营业执照扫描件不清晰"},
    )
    assert first.status_code == 200
    assert first.json()["status"] == "rejected"
    second = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "补充材料后复核"},
    )
    assert second.status_code == 409
    assert second.json()["code"] == "invalid_transition"


def test_review_requires_reason(make_channel, manager) -> None:
    channel_id = make_channel()
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "ok"},
    )
    assert response.status_code == 422

def test_review_requires_channel_manager_role_403(client, make_channel, staff) -> None:
    channel_id = make_channel()
    response = staff.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "越权尝试审批渠道资质"},
    )
    assert response.status_code == 403, response.text
    body = response.json()
    assert body["code"] == "FORBIDDEN_ROLE"
    assert body["detail"] == "role channel_manager is required"
