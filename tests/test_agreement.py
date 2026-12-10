from __future__ import annotations

import re
import uuid
from datetime import date

import pytest
from sqlalchemy import func, select, update

from app.models import Channel, ChannelAgreement, ChannelAuditLog

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
KEY_RE = re.compile(r"^[0-9a-f-]{36}/[0-9a-f]{32}\.pdf$")


def _sign(api, channel_id: str, effective_from: str, effective_to: str):
    return api.put_multipart(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        {"effective_from": effective_from, "effective_to": effective_to},
        PDF,
    )


def test_agreement_upload_returns_key_and_window(make_channel, manager, session) -> None:
    channel_id = make_channel(status="active")
    response = _sign(manager, channel_id, "2026-01-01", "2026-12-31")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["channel_id"] == channel_id
    assert body["effective_from"] == "2026-01-01"
    assert body["effective_to"] == "2026-12-31"
    assert KEY_RE.fullmatch(body["storage_key"]), body["storage_key"]
    assert body["days_to_expiry"] == (date(2026, 12, 31) - date.today()).days
    session.expire_all()
    agreement = session.scalars(select(ChannelAgreement)).one()
    assert agreement.file_key == body["storage_key"]
    assert agreement.valid_from == date(2026, 1, 1)
    assert agreement.valid_to == date(2026, 12, 31)
    assert agreement.signed_on == date.today()
    audit_actions = session.scalars(select(ChannelAuditLog.action)).all()
    assert audit_actions.count("agreement_updated") == 1


def test_agreement_upload_keeps_one_row_and_bumps_version(make_channel, manager, session) -> None:
    channel_id = make_channel(status="active")
    first = _sign(manager, channel_id, "2026-01-01", "2026-12-31")
    assert first.status_code == 200, first.text
    second = _sign(manager, channel_id, "2026-02-01", "2027-01-31")
    assert second.status_code == 200, second.text
    session.expire_all()
    rows = session.scalars(select(ChannelAgreement)).all()
    assert len(rows) == 1
    assert rows[0].version == 2
    assert rows[0].file_key == second.json()["storage_key"]
    assert rows[0].valid_to == date(2027, 1, 31)


def test_agreement_range_must_be_strictly_increasing(make_channel, manager) -> None:
    channel_id = make_channel(status="active")
    equal = _sign(manager, channel_id, "2026-06-01", "2026-06-01")
    assert equal.status_code == 422
    assert equal.json()["code"] == "AGREEMENT_RANGE_INVALID"
    backwards = _sign(manager, channel_id, "2026-06-01", "2026-05-01")
    assert backwards.status_code == 422
    assert backwards.json()["code"] == "AGREEMENT_RANGE_INVALID"


def test_terminated_channel_cannot_sign_agreement(make_channel, manager) -> None:
    channel_id = make_channel(status="terminated")
    response = _sign(manager, channel_id, "2026-01-01", "2026-12-31")
    assert response.status_code == 410
    assert response.json()["code"] == "CHANNEL_TERMINATED"


@pytest.mark.parametrize("api_fixture", ["staff", "org_admin"])
def test_non_manager_cannot_sign_agreement(make_channel, manager, request, api_fixture) -> None:
    channel_id = make_channel(status="active")
    api = request.getfixturevalue(api_fixture)
    response = _sign(api, channel_id, "2026-01-01", "2026-12-31")
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN_ROLE"


def test_list_filters_status(make_channel, manager) -> None:
    active_id = make_channel(status="active", valid_to=date(2026, 12, 31))
    make_channel()
    body = manager.get("/api/admin/ref/channels", params={"status": "active"}).json()
    assert [item["id"] for item in body["items"]] == [active_id]


def test_list_filters_partner_type(make_channel, manager) -> None:
    make_channel(status="active", partner_type="agency")
    referrer_id = make_channel(status="active", partner_type="referrer")
    body = manager.get("/api/admin/ref/channels", params={"partner_type": "referrer"}).json()
    assert [item["id"] for item in body["items"]] == [referrer_id]


def test_list_filters_owner_staff_id(make_channel, manager) -> None:
    make_channel(status="active", owner_staff_id="staff-1001")
    other_id = make_channel(status="active", owner_staff_id="staff-2002")
    body = manager.get("/api/admin/ref/channels", params={"owner_staff_id": "staff-2002"}).json()
    assert [item["id"] for item in body["items"]] == [other_id]


def test_list_filters_agreement_expiry_range(make_channel, manager) -> None:
    in_range_id = make_channel(status="active", valid_to=date(2026, 12, 31))
    make_channel(status="active", valid_to=date(2027, 6, 30))
    body = manager.get(
        "/api/admin/ref/channels",
        params={"agreement_valid_to_from": "2026-12-01", "agreement_valid_to_to": "2026-12-31"},
    ).json()
    assert [item["id"] for item in body["items"]] == [in_range_id]


def test_terminate_with_stale_agreement_version_is_409(make_channel, manager, session) -> None:
    channel_id = make_channel(status="active", valid_to=date(2026, 12, 31))
    bumped = _sign(manager, channel_id, "2026-02-01", "2027-01-31")
    assert bumped.status_code == 200
    session.expire_all()
    assert session.scalars(select(ChannelAgreement)).one().version == 2
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {
            "reason": "使用旧版本终止协议",
            "settle_after_termination": False,
            "agreement_version": 1,
        },
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "STALE_VERSION"
    session.expire_all()
    assert session.get(Channel, uuid.UUID(channel_id)).status == "active"


def test_two_terminations_only_one_version_bump(make_channel, manager, session) -> None:
    channel_id = make_channel(status="active", valid_to=date(2026, 12, 31))
    first = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"reason": "第一次终止", "settle_after_termination": False, "agreement_version": 1},
    )
    assert first.status_code == 200
    session.execute(
        update(Channel)
        .where(Channel.id == uuid.UUID(channel_id))
        .values(status="active")
        .execution_options(synchronize_session=False)
    )
    session.commit()
    second = manager.post(
        f"/api/admin/ref/channels/{channel_id}/terminate",
        {"reason": "并发第二次终止", "settle_after_termination": False, "agreement_version": 1},
    )
    assert second.status_code == 409
    assert second.json()["detail"] == "STALE_VERSION"
    session.expire_all()
    assert session.scalars(select(ChannelAgreement)).one().version == 2
