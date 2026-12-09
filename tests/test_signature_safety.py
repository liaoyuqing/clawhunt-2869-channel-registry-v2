from __future__ import annotations

import hmac
import uuid

from sqlalchemy import inspect

import app.security as security


def test_signature_compare_is_constant_time(manager, application_payload, monkeypatch):
    calls: list[tuple[str, str]] = []
    real = hmac.compare_digest

    def spy(left: str, right: str) -> bool:
        calls.append((left, right))
        return real(left, right)

    monkeypatch.setattr(security.hmac, "compare_digest", spy)
    r = manager.post("/api/ref/channels/apply", application_payload())
    assert r.status_code == 201, r.text
    assert calls, "signature verification must call hmac.compare_digest"
    assert all(len(a) == 64 and len(b) == 64 for a, b in calls)


def test_nonce_unique_per_actor(manager, staff, application_payload, session):
    nonce = "fixed-" + uuid.uuid4().hex
    first = manager.post("/api/ref/channels/apply", application_payload(), nonce=nonce)
    assert first.status_code == 201, first.text
    # Same actor, same nonce, different body: replayed signature.
    second = manager.post("/api/ref/channels/apply", application_payload(), nonce=nonce)
    assert second.status_code == 409, second.text
    assert second.json()["detail"] == "REPLAYED_SIGNATURE"
    # The uniqueness scope is one actor: another actor may reuse the nonce.
    third = staff.post("/api/ref/channels/apply", application_payload(), nonce=nonce)
    assert third.status_code == 201, third.text
    uniques = inspect(session.get_bind()).get_unique_constraints("ref_actor_nonce")
    assert any(
        row["name"] == "uq_ref_actor_nonce_actor_nonce"
        and set(row["column_names"]) == {"actor_id", "nonce"}
        for row in uniques
    )