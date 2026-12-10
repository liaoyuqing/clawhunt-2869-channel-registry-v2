from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, select, update

from app.models import ActorAccount, Channel, ChannelAuditLog
from tests.fixtures.uscc_cases import EDGE_CASES, FROZEN_CASES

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
    assert rule == "check_digit"
    assert len(uscc) == 18 and uscc[:17] == derived_from[:17]
    assert uscc[17] != expected
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == status, (label, response.text)
    body = response.json()
    assert body["code"] == "USCC_CHECK_DIGIT_INVALID"
    assert body["index"] == 17
    assert f"expected {expected}" in body["detail"]



def test_frozen_fixture_is_static() -> None:
    assert [c[1] for c in FROZEN_CASES] == [
        "225QH3F09MN07MUPJ7",
        "FQCEW659BPQD60FWTD",
        "EJ7BG7FWWUHF6PL71K",
        "225QH3F09MN07MUPJ8",
        "FQCEW659BPQD60FWTF",
        "EJ7BG7FWWUHF6PL71N",
    ]
    assert {c[6] for c in NEGATIVE} == {"check_digit"}


def test_apply_handles_robustness_edges(manager, application_payload) -> None:
    for label, bad, expected_status, rule in EDGE_CASES:
        response = manager.post("/api/ref/channels/apply", application_payload(uscc=bad))
        assert response.status_code == expected_status, (label, response.text)
        body = response.json()
        assert body["code"] == "USCC_FORMAT_INVALID", label
        assert 0 <= body["index"] <= 18, label
        if rule == "charset_outside":
            assert "outside GB 32100-2016" in body["detail"], label
        elif rule == "truncated_17":
            assert "exactly 18" in body["detail"], label


def test_surrounding_space_is_normalised(manager, application_payload, session) -> None:
    good = FROZEN_CASES[0][1]
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=f" {good} "))
    assert response.status_code == 201, response.text
    assert response.json()["uscc"] == good
    channel = session.scalar(select(Channel).where(Channel.uscc == good))
    assert channel is not None and channel.uscc == good


def test_lowercase_input_normalised_to_upper(manager, application_payload, session) -> None:
    good = FROZEN_CASES[1][1]
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=good.lower()))
    assert response.status_code == 201, response.text
    assert response.json()["uscc"] == good
    channel = session.scalar(select(Channel).where(Channel.uscc == good))
    assert channel is not None and channel.uscc == good and channel.uscc.isupper()


def test_wrong_check_digit_is_422(manager, application_payload, session) -> None:
    bad = FROZEN_CASES[3][1]
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=bad))
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "USCC_CHECK_DIGIT_INVALID"
    assert response.json()["index"] == 17
    assert session.scalar(select(func.count()).select_from(Channel)) == 0


def test_uscc_valid_value_is_stored_verbatim(manager, application_payload, session) -> None:
    good = FROZEN_CASES[2][1]
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=good))
    assert response.status_code == 201, response.text
    assert response.json()["uscc"] == good
    channel = session.scalar(select(Channel).where(Channel.uscc == good))
    assert channel is not None and channel.uscc == good and len(channel.uscc) == 18


def test_duplicate_uscc_returns_409(manager, application_payload) -> None:
    payload = application_payload()
    assert manager.post("/api/ref/channels/apply", payload).status_code == 201
    second = manager.post("/api/ref/channels/apply", payload)
    assert second.status_code == 409
    assert second.json()["code"] == "DUPLICATE_USCC"


def test_duplicate_uscc_case_insensitive_returns_409(manager, application_payload) -> None:
    payload = application_payload()
    assert manager.post("/api/ref/channels/apply", payload).status_code == 201
    variant = dict(payload, uscc=str(payload["uscc"]).lower())
    second = manager.post("/api/ref/channels/apply", variant)
    assert second.status_code == 409
    assert second.json()["code"] == "DUPLICATE_USCC"


def test_soft_deleted_uscc_can_be_reused(
    manager, application_payload, session
) -> None:
    payload = application_payload()
    first = manager.post("/api/ref/channels/apply", payload)
    assert first.status_code == 201
    session.execute(
        update(Channel)
        .where(Channel.id == uuid.UUID(first.json()["id"]))
        .values(deleted_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    session.commit()
    again = manager.post("/api/ref/channels/apply", payload)
    assert again.status_code == 201, again.text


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

def test_create_channel_invalid_uscc_422_with_index(manager, application_payload, session) -> None:
    response = manager.post(
        "/api/ref/channels/apply", application_payload(uscc="225QH3F09MN07MUPJ8")
    )
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == "USCC_CHECK_DIGIT_INVALID"
    assert body["index"] == 17
    assert session.scalar(select(func.count()).select_from(Channel)) == 0

def test_db_rejects_lowercase_uscc(make_channel, session) -> None:
    channel_id = make_channel()
    good = FROZEN_CASES[0][1]
    with pytest.raises(IntegrityError):
        session.execute(
            update(Channel).where(Channel.id == uuid.UUID(str(channel_id))).values(uscc=good.lower())
        )
        session.flush()
    session.rollback()
