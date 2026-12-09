from __future__ import annotations

import pytest

from tests.fixtures.uscc_cases import FROZEN_CASES

POSITIVE = [c for c in FROZEN_CASES if c[2] == 201]
NEGATIVE = [c for c in FROZEN_CASES if c[2] == 422]


@pytest.mark.parametrize("label,uscc,status,expected,provided", POSITIVE)
def test_apply_accepts_valid_uscc(manager, application_payload, label, uscc, status, expected, provided) -> None:
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == status, (label, response.text)
    body = response.json()
    assert body["uscc"] == uscc
    assert body["status"] == "pending_review"
    assert body["channel_no"].startswith("CH-")


@pytest.mark.parametrize("label,uscc,status,expected,provided", NEGATIVE)
def test_apply_rejects_bad_check_digit_with_422(manager, application_payload, label, uscc, status, expected, provided) -> None:
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == status, (label, response.text)
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "uscc"
    assert offered_check(uscc) != expected
    assert f"expected {expected}" in detail[0]["msg"]


def offered_check(uscc: str) -> str:
    return uscc[17]


def test_frozen_fixture_is_static() -> None:
    assert [c[1] for c in FROZEN_CASES] == [
        "9N251CPL40HN0MRJUF",
        "A9EHH71AQ1AJM4FLXN",
        "GBL4W1PJ85UQ3X00NK",
        "225QH3F09MN07MUPJF",
        "QCEW659BPQD60FWTEJ",
        "7BG7FWWUHF6PL715X1",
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
