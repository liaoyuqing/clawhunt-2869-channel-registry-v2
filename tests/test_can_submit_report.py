from __future__ import annotations

import uuid

import pytest

from app.services.reports import can_submit_report


@pytest.mark.parametrize("status", ["suspended", "terminated"])
def test_blocked_statuses_cannot_submit(make_channel, session, status) -> None:
    channel_id = make_channel(status=status)
    assert can_submit_report(session, uuid.UUID(channel_id)) is False
    assert can_submit_report(session, channel_id) is False


def test_active_channel_can_submit(make_channel, session) -> None:
    channel_id = make_channel(status="active")
    assert can_submit_report(session, uuid.UUID(channel_id)) is True


def test_unapproved_and_unknown_channels_cannot_submit(make_channel, session) -> None:
    pending = make_channel()
    assert can_submit_report(session, uuid.UUID(pending)) is False
    assert can_submit_report(session, uuid.uuid4()) is False
    with pytest.raises(ValueError):
        can_submit_report(session, "not-a-uuid")


def test_eligibility_endpoint_mirrors_function(make_channel, manager) -> None:
    channel_id = make_channel(status="suspended")
    response = manager.get(f"/api/ref/channels/{channel_id}/report-eligibility")
    assert response.status_code == 200
    assert response.json()["can_submit_report"] is False
    assert response.json()["status"] == "suspended"


def test_can_submit_report_false_for_rejected(make_channel, session, manager) -> None:
    channel_id = make_channel()
    rejected = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "reject", "reason": "材料不齐，退回"},
    )
    assert rejected.status_code == 200
    assert can_submit_report(session, uuid.UUID(channel_id)) is False

def test_can_submit_report_false_for_suspended(make_channel, session) -> None:
    channel_id = make_channel(status="suspended")
    assert can_submit_report(session, uuid.UUID(channel_id)) is False


def test_can_submit_report_false_for_terminated(make_channel, session) -> None:
    channel_id = make_channel(status="terminated")
    assert can_submit_report(session, uuid.UUID(channel_id)) is False


def test_can_submit_report_true_for_active(make_channel, session) -> None:
    channel_id = make_channel(status="active")
    assert can_submit_report(session, uuid.UUID(channel_id)) is True
