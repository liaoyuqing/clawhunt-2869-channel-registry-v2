from __future__ import annotations

import json
import os
import random
import secrets
import time
import uuid
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import create_app
from app.models import ActorAccount, ActorKey
from app.security import body_sha256, build_signature
from tests.uscc_factory import make_valid

ORG_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
# Only the leading bytes are sniffed, so a PDF header is enough for uploads.
DEMO_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"

# Roles live in ref_actor, never in the request. Secrets are generated for each
# test session with secrets.token_hex; no key material is stored in the repo.
ACTOR_ROLES = {
    "staff-1001": "channel_manager",
    "staff-2002": "staff",
    "staff-3003": "org_admin",
}
ACTOR_SECRETS = {actor_id: secrets.token_hex(32) for actor_id in ACTOR_ROLES}
ACTOR_KEY_IDS = {actor_id: "test-" + secrets.token_hex(8) for actor_id in ACTOR_ROLES}


@pytest.fixture(scope="session")
def engine():
    postgres_url = os.getenv("TEST_DATABASE_URL")
    url = postgres_url or os.getenv("TEST_SQLITE_URL") or "sqlite+pysqlite:///:memory:"
    if not postgres_url and not os.getenv("TEST_SQLITE_URL"):
        print(
            "no database env var: using SQLite offline mode; "
            "set TEST_DATABASE_URL for PostgreSQL 16 integration tests",
            flush=True,
        )
    if url.startswith("sqlite"):
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(eng)
    else:
        eng = create_engine(url, pool_pre_ping=True, future=True)
        if "ref_channel" not in inspect(eng).get_table_names():
            raise RuntimeError(
                "TEST_DATABASE_URL points at a schema without ref_channel; "
                "run 'alembic upgrade head' against it first"
            )
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    sess = factory()
    yield sess
    sess.rollback()
    for table in reversed(Base.metadata.sorted_tables):
        sess.execute(delete(table))
    sess.commit()
    sess.close()


@pytest.fixture()
def client(session):
    app = create_app()

    def _override():
        yield session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def actors(session):
    rows: dict[str, ActorAccount] = {}
    for actor_id, role in ACTOR_ROLES.items():
        row = ActorAccount(
            actor_id=actor_id,
            role=role,
            org_id=ORG_ID,
            site_id=SITE_ID,
            created_by="fixture:seed",
        )
        session.add(row)
        session.add(
            ActorKey(
                key_id=ACTOR_KEY_IDS[actor_id],
                actor_id=actor_id,
                secret_value=ACTOR_SECRETS[actor_id],
            )
        )
        rows[actor_id] = row
    session.commit()
    return rows


def encode_multipart(
    fields: dict[str, str],
    filename: str,
    content: bytes,
    content_type: str = "application/pdf",
) -> tuple[bytes, str]:
    """Build the exact multipart body so the signature covers the real bytes."""
    boundary = "----ref" + secrets.token_hex(8)
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
                f"\r\n\r\n{value}\r\n"
            ).encode("utf-8")
        )
    chunks.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file";'
            f' filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'
        ).encode("utf-8")
        + content
        + b"\r\n"
    )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


class SignedApi:
    """Test client that signs every request the way the gateway would."""

    def __init__(
        self, client: TestClient, actor_id: str, role: str, signing_secret: str, key_id: str
    ) -> None:
        self._client = client
        self.actor_id = actor_id
        self.role = role
        self.signing_secret = signing_secret
        self.key_id = key_id
        self._seq = 0

    @staticmethod
    def _body(payload: Any) -> bytes:
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def headers(
        self,
        method: str,
        path: str,
        body: bytes = b"",
        *,
        timestamp: int | None = None,
        declared_role: str | None = None,
        signature: str | None = None,
        actor_id: str | None = None,
        signing_secret: str | None = None,
        key_id: str | None = None,
        nonce: str | None = None,
        query: str = "",
    ) -> dict[str, str]:
        if timestamp is None:
            self._seq += 1
            ts = int(time.time()) + (self._seq % 120)
        else:
            ts = timestamp
        key = self.signing_secret if signing_secret is None else signing_secret
        nonce_value = nonce or secrets.token_hex(16)
        digest = signature or build_signature(
            key, method, path, body_sha256(body), ts, nonce_value,
            query=query,
        )
        headers = {
            "X-Actor-Id": self.actor_id if actor_id is None else actor_id,
            "X-Actor-Key-Id": self.key_id if key_id is None else key_id,
            "X-Actor-Timestamp": str(ts),
            "X-Actor-Nonce": nonce_value,
            "X-Actor-Signature": digest,
            "X-Request-Id": "req-" + secrets.token_hex(8),
        }
        if declared_role is not None:
            headers["X-Actor-Role"] = declared_role
        if body:
            headers["Content-Type"] = "application/json"
        return headers

    def request(
        self,
        method: str,
        path: str,
        payload: Any | None = None,
        params: dict[str, Any] | None = None,
        **signing: Any,
    ) -> Any:
        body = self._body(payload) if payload is not None else b""
        raw_path, _, query = path.partition("?")
        if params:
            extra = urlencode(sorted(params.items()), doseq=True)
            query = "&".join(part for part in (query, extra) if part)
        headers = self.headers(method, raw_path, body, query=query, **signing)
        url = raw_path + ("?" + query if query else "")
        return self._client.request(method, url, content=body or None, headers=headers)

    def get(self, path: str, params: dict[str, Any] | None = None, **signing: Any) -> Any:
        return self.request("GET", path, params=params, **signing)

    def post(self, path: str, payload: Any | None = None, **signing: Any) -> Any:
        return self.request("POST", path, payload=payload, **signing)

    def post_bytes(self, path: str, body: bytes, **signing: Any) -> Any:
        """POST a raw document body; only the signature headers are added."""
        raw_path, _, query = path.partition("?")
        headers = self.headers("POST", raw_path, body, query=query, **signing)
        return self._client.post(
            raw_path + ("?" + query if query else ""), content=body, headers=headers
        )

    def put(self, path: str, payload: Any | None = None, **signing: Any) -> Any:
        return self.request("PUT", path, payload=payload, **signing)

    def put_multipart(
        self,
        path: str,
        fields: dict[str, str],
        content: bytes,
        filename: str = "agreement.pdf",
        **signing: Any,
    ) -> Any:
        """PUT one multipart document; the signature covers the exact body."""
        body, content_type = encode_multipart(fields, filename, content)
        raw_path, _, query = path.partition("?")
        headers = self.headers("PUT", raw_path, body, query=query, **signing)
        headers["Content-Type"] = content_type
        return self._client.put(raw_path, content=body, headers=headers)


@pytest.fixture()
def manager(client, actors) -> SignedApi:
    return SignedApi(client, "staff-1001", "channel_manager", ACTOR_SECRETS["staff-1001"], ACTOR_KEY_IDS["staff-1001"])


@pytest.fixture()
def staff(client, actors) -> SignedApi:
    return SignedApi(client, "staff-2002", "staff", ACTOR_SECRETS["staff-2002"], ACTOR_KEY_IDS["staff-2002"])


@pytest.fixture()
def org_admin(client, actors) -> SignedApi:
    return SignedApi(client, "staff-3003", "org_admin", ACTOR_SECRETS["staff-3003"], ACTOR_KEY_IDS["staff-3003"])


@pytest.fixture()
def application_payload():
    def _payload(**overrides: object) -> dict[str, object]:
        seed = uuid.uuid4().int
        body = dict(
            name="虚构渠道服务社",
            partner_type="agency",
            uscc=make_valid(random.Random(seed)),
            contact_name="联系人甲",
            contact_phone="13800000000",
            intent_note="希望承接园区会员企业的转介绍与到访转化业务。",
            license_file_key=f"{ORG_ID}/" + "0" * 32 + ".pdf",
            owner_staff_id="staff-1001",
        )
        body.update(overrides)
        return body

    return _payload


@pytest.fixture()
def make_channel(manager, application_payload):
    def _make(
        status: str = "pending_review",
        valid_to=None,
        owner_staff_id: str | None = "staff-1001",
        **overrides: object,
    ) -> str:
        r = manager.post(
            "/api/ref/channels/apply",
            application_payload(owner_staff_id=owner_staff_id, **overrides),
        )
        assert r.status_code == 201, r.text
        channel_id = r.json()["id"]
        if status != "pending_review":
            rv = manager.post(
                f"/api/admin/ref/channels/{channel_id}/review",
                {"decision": "approve", "reason": "资质材料齐全，同意接入"},
            )
            assert rv.status_code == 200, rv.text
        if status == "suspended":
            rs = manager.post(
                f"/api/admin/ref/channels/{channel_id}/suspend",
                {"reason": "合作协议到期，暂停报备"},
            )
            assert rs.status_code == 200, rs.text
        if status == "terminated":
            rt = manager.post(
                f"/api/admin/ref/channels/{channel_id}/terminate",
                {"reason": "合作终止，渠道方退出", "settle_after_termination": True},
            )
            assert rt.status_code == 200, rt.text
        if valid_to is not None:
            ra = manager.put_multipart(
                f"/api/admin/ref/channels/{channel_id}/agreement",
                {"effective_from": "2026-01-01", "effective_to": valid_to.isoformat()},
                DEMO_PDF,
            )
            assert ra.status_code == 200, ra.text
        return channel_id

    return _make
