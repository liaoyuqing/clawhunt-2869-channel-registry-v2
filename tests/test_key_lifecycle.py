from __future__ import annotations

import secrets
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import ActorKey, ActorNonce
from app.services.nonce import purge_expired_nonces
from scripts.rotate_actor_key import rotate
from scripts.seed_actors import parse_keys


def test_parse_keys_requires_env() -> None:
    with pytest.raises(SystemExit):
        parse_keys(None)


def test_parse_keys_rejects_short_secret() -> None:
    with pytest.raises(SystemExit):
        parse_keys('{"alice": "short"}')


def test_retired_key_is_401(manager, session, actors, application_payload) -> None:
    key = session.scalar(select(ActorKey).where(ActorKey.key_id == manager.key_id))
    key.retired_at = datetime.now(timezone.utc)
    session.commit()
    response = manager.post("/api/ref/channels/apply", application_payload())
    assert response.status_code == 401
    assert response.json()["detail"] == "KEY_RETIRED"


def test_unknown_key_is_401(manager, application_payload) -> None:
    response = manager.post(
        "/api/ref/channels/apply", application_payload(), key_id="no-such-key"
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "unknown actor key"


def test_rotation_issues_a_new_key_and_retires_the_old(manager, session, actors, application_payload) -> None:
    new_key_id, new_secret = rotate(session, "staff-1001")
    assert new_key_id != manager.key_id
    old = session.scalar(select(ActorKey).where(ActorKey.key_id == manager.key_id))
    session.refresh(old)
    assert old.retired_at is not None
    response = manager.post(
        "/api/ref/channels/apply", application_payload(), key_id=new_key_id, signing_secret=new_secret
    )
    assert response.status_code == 201, response.text
    old_response = manager.post("/api/ref/channels/apply", application_payload())
    assert old_response.status_code == 401
    assert old_response.json()["detail"] == "KEY_RETIRED"


def test_purge_removes_only_expired_nonces(session, actors) -> None:
    moment = datetime.now(timezone.utc)
    session.add_all(
        [
            ActorNonce(
                signature=secrets.token_hex(32), actor_id="staff-1001",
                nonce=secrets.token_hex(8), body_hash=secrets.token_hex(32),
                seen_at=moment - timedelta(seconds=601),
            ),
            ActorNonce(
                signature=secrets.token_hex(32), actor_id="staff-1001",
                nonce=secrets.token_hex(8), body_hash=secrets.token_hex(32),
                seen_at=moment - timedelta(seconds=60),
            ),
            ActorNonce(
                signature=secrets.token_hex(32), actor_id="staff-1001",
                nonce=secrets.token_hex(8), body_hash=secrets.token_hex(32),
                seen_at=moment,
            ),
        ]
    )
    session.commit()
    removed = purge_expired_nonces(session, now=moment)
    assert removed == 1
    left = session.scalars(select(ActorNonce)).all()
    assert len(left) == 2


def test_purged_signature_still_cannot_be_replayed(manager, application_payload) -> None:
    payload = application_payload()
    body = manager._body(payload)
    stale_ts = int(time.time()) - 3600
    headers = manager.headers("POST", "/api/ref/channels/apply", body, timestamp=stale_ts)
    response = manager._client.post("/api/ref/channels/apply", content=body, headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "actor timestamp outside the allowed window"
