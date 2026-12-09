from __future__ import annotations

import hashlib
import uuid

from app.models import Channel
from app.services import uploads

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _upload(manager, channel_id: str, data: bytes):
    return manager.post_bytes(f"/api/ref/channels/{channel_id}/license-file", data)


def test_upload_rejects_non_pdf_magic(manager, make_channel, session):
    channel_id = make_channel()
    r = _upload(manager, channel_id, b"GIF89a\x01\x00\x01\x00")
    assert r.status_code == 415, r.text
    assert r.json()["code"] == "UNSUPPORTED_MEDIA_TYPE"
    channel = session.get(Channel, uuid.UUID(channel_id))
    session.refresh(channel)
    assert channel.license_sha256 is None


def test_upload_rejects_oversize(manager, make_channel):
    channel_id = make_channel()
    oversized = b"%PDF-" + b"0" * uploads.MAX_UPLOAD_BYTES
    r = _upload(manager, channel_id, oversized)
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "PAYLOAD_TOO_LARGE"


def test_upload_stores_sha256_not_bytes(manager, make_channel, session):
    channel_id = make_channel()
    r = _upload(manager, channel_id, PDF)
    assert r.status_code == 200, r.text
    body = r.json()
    digest = hashlib.sha256(PDF).hexdigest()
    assert body["sha256"] == digest
    assert body["byte_size"] == len(PDF)
    assert body["content_type"] == "application/pdf"
    assert body["storage_key"].startswith("licenses/") and body["storage_key"].endswith(".pdf")
    channel = session.get(Channel, uuid.UUID(channel_id))
    session.refresh(channel)
    assert channel.license_file_key == body["storage_key"]
    assert channel.license_sha256 == digest
    assert channel.license_byte_size == len(PDF)
    # Only metadata is persisted: no column may hold the document bytes.
    for column in Channel.__table__.columns:
        value = getattr(channel, column.key)
        if isinstance(value, str):
            assert "PDF-1.7" not in value