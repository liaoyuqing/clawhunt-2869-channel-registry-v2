from __future__ import annotations

import pytest

from app.uscc import USCC_CHECK_CHARS, check_digit
from tests.fixtures.uscc_cases import FROZEN_CASES
from tests.uscc_factory import ADMIN_DIVISIONS

POSITIVE = [row for row in FROZEN_CASES if row[2] == 201]
NEGATIVE = [row for row in FROZEN_CASES if row[2] == 422]


@pytest.mark.parametrize("label,uscc,status,expected,provided,parent,rule", POSITIVE)
def test_ac1_positive_returns_201(manager, application_payload, label, uscc, status, expected, provided, parent, rule):
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == 201, (label, response.text)
    assert response.json()["uscc"] == uscc
    assert response.json()["status"] == "pending_review"


@pytest.mark.parametrize("label,uscc,status,expected,provided,parent,rule", NEGATIVE)
def test_ac1_negative_returns_422(manager, application_payload, label, uscc, status, expected, provided, parent, rule):
    assert len(uscc) == 18 and uscc[:17] == parent[:17]
    assert rule == "check_digit" and uscc[17] != expected
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=uscc))
    assert response.status_code == 422, (label, response.text)
    body = response.json()
    assert body["code"] == "USCC_CHECK_DIGIT_INVALID"
    assert body["index"] == 17
    assert f"expected {expected}" in body["detail"]


@pytest.mark.parametrize("uscc,parent,expected", [(r[1], r[5], r[3]) for r in NEGATIVE])
def test_ac1_negative_is_only_the_check_digit(uscc, parent, expected):
    assert uscc[:17] == parent[:17]
    assert uscc[17] in USCC_CHECK_CHARS and uscc[17] != expected
    assert check_digit(uscc[:17]) == expected


@pytest.mark.parametrize("label,uscc,status,expected,provided,parent,rule", POSITIVE)
def test_positive_cases_have_valid_prefix_structure(label, uscc, status, expected, provided, parent, rule):
    # GB 32100-2016 block 1-2: 91 enterprise / 92 individual business; block 3-8
    # is a real administrative division code, so every positive is registrable.
    assert len(uscc) == 18, label
    assert uscc[:2] in {"91", "92"}, label
    assert uscc[2:8].isdigit(), label
    assert uscc[2:8] in ADMIN_DIVISIONS, label
    assert uscc[8:17].isalnum(), label


def test_charset_error_is_not_reported_as_check_digit(manager, application_payload):
    good = POSITIVE[0][1]
    bad = good[:17] + "Z"
    response = manager.post("/api/ref/channels/apply", application_payload(uscc=bad))
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == "USCC_FORMAT_INVALID"
    assert body["index"] == 17
    assert "outside GB 32100-2016" in body["detail"]
    assert "check digit mismatch" not in body["detail"]
