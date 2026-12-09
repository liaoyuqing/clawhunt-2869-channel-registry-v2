from __future__ import annotations

import logging
import secrets
import time

from app.models import Channel


def test_unsigned_request_is_401(client, application_payload) -> None:
    response = client.post("/api/ref/channels/apply", json=application_payload())
    assert response.status_code == 401
    assert response.json()["detail"] == "signed actor headers are required"


def test_partial_headers_are_401(client, application_payload) -> None:
    response = client.post(
        "/api/ref/channels/apply",
        json=application_payload(),
        headers={"X-Actor-Id": "staff-1001"},
    )
    assert response.status_code == 401


def test_bad_signature_is_401(manager, application_payload) -> None:
    response = manager.post(
        "/api/ref/channels/apply",
        application_payload(),
        signature="0" * 64,
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "SIGNATURE_MISMATCH"


def test_tampered_body_is_401(manager, application_payload) -> None:
    payload = application_payload()
    body = manager._body(payload)
    headers = manager.headers("POST", "/api/ref/channels/apply", body)
    tampered = payload | {"contact_phone": "13900000000"}
    response = manager._client.post(
        "/api/ref/channels/apply", content=manager._body(tampered), headers=headers
    )
    assert response.status_code == 401


def test_stale_timestamp_is_401(manager, application_payload) -> None:
    response = manager.post(
        "/api/ref/channels/apply",
        application_payload(),
        timestamp=int(time.time()) - 3600,
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "actor timestamp outside the allowed window"


def test_unknown_actor_is_401(manager, application_payload) -> None:
    response = manager.post(
        "/api/ref/channels/apply",
        application_payload(),
        actor_id="staff-9999",
        signing_secret="unknown",
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "unknown actor"


def test_role_header_mismatch_is_403(manager, make_channel) -> None:
    channel_id = make_channel()
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "伪造角色头测试"},
        declared_role="staff",
    )
    assert response.status_code == 403
    assert "does not match" in response.json()["detail"]


def test_staff_role_in_headers_cannot_escalate(make_channel, staff) -> None:
    channel_id = make_channel()
    response = staff.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "伪造管理员头测试"},
        declared_role="channel_manager",
    )
    assert response.status_code == 403

def test_identical_retry_returns_the_original_response(manager, application_payload) -> None:
    payload = application_payload()
    body = manager._body(payload)
    headers = manager.headers("POST", "/api/ref/channels/apply", body, timestamp=int(time.time()))
    first = manager._client.post("/api/ref/channels/apply", content=body, headers=headers)
    assert first.status_code == 201, first.text
    second = manager._client.post("/api/ref/channels/apply", content=body, headers=headers)
    assert second.status_code == 201, second.text
    assert second.headers["X-Idempotent-Replay"] == "true"
    assert second.json() == first.json()


def test_non_2xx_response_is_not_replayed(manager, application_payload) -> None:
    payload = application_payload(uscc="225QH3F09MN07MUPJ8")
    body = manager._body(payload)
    headers = manager.headers(
        "POST", "/api/ref/channels/apply", body, nonce=secrets.token_hex(16)
    )
    first = manager._client.post("/api/ref/channels/apply", content=body, headers=headers)
    assert first.status_code == 422, first.text
    second = manager._client.post("/api/ref/channels/apply", content=body, headers=headers)
    assert second.status_code == 409, second.text
    assert "replayed_status=422" in second.json()["detail"]


def test_failed_request_with_new_nonce_is_processed_again(manager, application_payload) -> None:
    payload = application_payload(uscc="225QH3F09MN07MUPJ8")
    body = manager._body(payload)
    first_headers = manager.headers(
        "POST", "/api/ref/channels/apply", body, nonce=secrets.token_hex(16)
    )
    second_headers = manager.headers(
        "POST", "/api/ref/channels/apply", body, nonce=secrets.token_hex(16)
    )
    assert manager._client.post(
        "/api/ref/channels/apply", content=body, headers=first_headers
    ).status_code == 422
    retried = manager._client.post(
        "/api/ref/channels/apply", content=body, headers=second_headers
    )
    assert retried.status_code == 422, retried.text


def test_omitting_role_header_keeps_server_side_role(manager, make_channel) -> None:
    channel_id = make_channel()
    response = manager.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "不带角色头的正常审核"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "active"


def test_omitting_role_header_cannot_escalate_staff(make_channel, staff) -> None:
    channel_id = make_channel()
    response = staff.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        {"decision": "approve", "reason": "员工不带角色头尝试审核"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "role channel_manager is required"
    assert response.json()["code"] == "FORBIDDEN_ROLE"

def test_query_string_is_part_of_the_signature(manager) -> None:
    path = "/api/admin/ref/channels"
    headers = manager.headers("GET", path, query="status=active")
    ok = manager._client.get(path + "?status=active", headers=headers)
    assert ok.status_code == 200, ok.text


def test_changed_query_value_is_401(manager) -> None:
    path = "/api/admin/ref/channels"
    headers = manager.headers("GET", path, query="status=active")
    response = manager._client.get(path + "?status=pending_review", headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "SIGNATURE_MISMATCH"


def test_added_query_parameter_is_401(manager) -> None:
    path = "/api/admin/ref/channels"
    headers = manager.headers("GET", path)
    response = manager._client.get(path + "?status=active", headers=headers)
    assert response.status_code == 401


def test_removed_query_parameter_is_401(manager) -> None:
    path = "/api/admin/ref/channels"
    headers = manager.headers("GET", path, query="status=active")
    response = manager._client.get(path, headers=headers)
    assert response.status_code == 401


def test_query_parameter_order_is_normalized(manager) -> None:
    path = "/api/admin/ref/channels"
    headers = manager.headers("GET", path, query="x-a=1&x-b=2")
    response = manager._client.get(path + "?x-b=2&x-a=1", headers=headers)
    assert response.status_code == 200, response.text

def test_request_log_never_contains_secret(manager, caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.request")
    headers = manager.headers("GET", "/healthz")
    headers["X-Actor-Secret"] = manager.signing_secret
    response = manager._client.get("/healthz", headers=headers)
    assert response.status_code == 200
    logged = caplog.text
    assert "app.request" in logged
    assert manager.signing_secret not in logged
    assert manager.actor_id in logged
    assert manager.key_id in logged

def test_same_nonce_and_body_returns_the_first_response(manager, application_payload) -> None:
    path = "/api/ref/channels/apply"
    payload = application_payload()
    body = manager._body(payload)
    headers = manager.headers("POST", path, body, nonce="retry-" + secrets.token_hex(8))
    first = manager._client.post(path, content=body, headers=headers)
    second = manager._client.post(path, content=body, headers=headers)
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert second.json() == first.json()


def test_same_nonce_with_a_different_body_is_409(manager, application_payload) -> None:
    path = "/api/ref/channels/apply"
    nonce = "diff-" + secrets.token_hex(8)
    first_payload = application_payload()
    first_body = manager._body(first_payload)
    first_headers = manager.headers("POST", path, first_body, nonce=nonce)
    assert manager._client.post(path, content=first_body, headers=first_headers).status_code == 201
    second_payload = application_payload(name="另一个虚构渠道服务社")
    second_body = manager._body(second_payload)
    second_headers = manager.headers("POST", path, second_body, nonce=nonce)
    response = manager._client.post(path, content=second_body, headers=second_headers)
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "REPLAYED_SIGNATURE"