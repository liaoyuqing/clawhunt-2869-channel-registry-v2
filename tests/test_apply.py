from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import ActorAccount, Channel, ChannelAuditLog
from tests.fixtures.uscc_cases import FROZEN_CASES

POSITIVE = [c for c in FROZEN_CASES if c[2] == 201]
NEGATIVE = [c for c in FROZEN_CASES if c[2] == 422]


@pytest.mark.parametrize("label,uscc,status,expected,provided,derived_from,rule", POSITIVE)
def test_apply_accepts_valid_uscc(manager, application_payload, label, uscc, status, expected, provided, derived_from, rule) -> None:
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == status, (label, response.text)
    body = response.json()
    assert body["uscc"] == uscc
    assert body["status"] == "pending_review"
    assert body["channel_no"].startswith("CH-")


@pytest.mark.parametrize("label,uscc,status,expected,provided,derived_from,rule", NEGATIVE)
def test_apply_rejects_bad_check_digit_with_422(manager, application_payload, label, uscc, status, expected, provided, derived_from, rule) -> None:
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == status, (label, response.text)
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "uscc"
    if rule == "check_digit_replacement":
        assert offered_check(uscc) != expected
        assert f"expected {expected}" in detail[0]["msg"]
    elif rule == "charset_outside":
        assert "Z" in uscc
        assert "outside GB 32100-2016 charset" in detail[0]["msg"]
    else:
        assert len(uscc) == 17
        assert "exactly 18" in detail[0]["msg"]
    assert uscc != derived_from


def offered_check(uscc: str) -> str:
    return uscc[17]


def test_frozen_fixture_is_static() -> None:
    assert [c[1] for c in FROZEN_CASES] == [
        "225QH3F09MN07MUPJ7",
        "FQCEW659BPQD60FWTD",
        "EJ7BG7FWWUHF6PL71K",
        "225QH3F09MN07MUPJ8",
        "FQCEW6Z9BPQD60FWTD",
        "EJ7BG7FWWUHF6PL71",
    ]


def test_apply_rejects_short_and_bad_charset(manager, application_payload) -> None:
    good = POSITIVE[0][1]
    for bad in (good[:17], good[:17] + "#", good[:17] + "O"):
        response = manager.post("/api/ref/channels/apply", application_payload(uscc=bad))
        assert response.status_code == 422, (bad, response.text)


def test_duplicate_uscc_conflicts(manager, application_payload) -> None:
    payload = application_payload()
    first = manager.post("/api/ref/channels/apply", payload)
    assert first.status_code == 201
    second = manager.post("/api/ref/channels/apply", payload)
    assert second.status_code == 409
    assert second.json()["code"] == "conflict"


def test_apply_requires_actor(client, application_payload) -> None:
    response = client.post("/api/ref/channels/apply", json=application_payload())
    assert response.status_code == 401

def test_owner_must_be_in_the_same_org(session, manager, application_payload) -> None:
    session.add(
        ActorAccount(
            actor_id="outsider-1",
            role="staff",
            org_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
            site_id=uuid.UUID("44444444-4444-4444-4444-444444444444"),
            created_by="test:cross-org",
        )
    )
    session.commit()
    response = manager.post(
        "/api/ref/channels/apply", application_payload(owner_staff_id="outsider-1")
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "OWNER_STAFF_NOT_IN_ORG"


def test_unknown_owner_is_422(manager, application_payload) -> None:
    response = manager.post(
        "/api/ref/channels/apply", application_payload(owner_staff_id="ghost-9999")
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "OWNER_STAFF_NOT_IN_ORG"


def test_same_org_owner_is_accepted_and_audited(session, manager, application_payload) -> None:
    response = manager.post(
        "/api/ref/channels/apply", application_payload(owner_staff_id="staff-2002")
    )
    assert response.status_code == 201, response.text
    channel_id = uuid.UUID(response.json()["id"])
    channel = session.get(Channel, channel_id)
    assert channel is not None and channel.owner_staff_id == "staff-2002"
    audit_row = session.scalar(
        select(ChannelAuditLog).where(
            ChannelAuditLog.channel_id == channel_id,
            ChannelAuditLog.action == "apply",
        )
    )
    assert audit_row is not None
    assert audit_row.actor_id == "staff-1001"
