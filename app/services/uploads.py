from __future__ import annotations

"""Licence document intake: magic-number sniffing, size cap, metadata only.

The uploaded bytes are hashed and discarded. The row keeps the generated
storage key, the SHA-256 digest, the byte size and the sniffed media type;
it never keeps the document itself.
"""

import hashlib
import re
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Channel
from .errors import InvalidStorageKey, UnsupportedMedia, UploadTooLarge

# (magic prefix, key extension, media type). A declared Content-Type or a file
# name is never trusted: only the leading bytes decide the document type.
MAGIC_TYPES: tuple[tuple[bytes, str, str], ...] = (
    (b"%PDF-", ".pdf", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
    (b"\xff\xd8\xff", ".jpg", "image/jpeg"),
    (b"PK\x03\x04", ".zip", "application/zip"),
)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# org UUID directory, 32 lowercase hex characters, one whitelisted extension.
STORAGE_KEY_RE = re.compile(r"^[0-9a-f-]{36}/[0-9a-f]{32}\.(pdf|png|jpg|zip)$")


def upload_base() -> Path:
    """Absolute upload root: the only directory a storage key may sit under."""
    return Path(get_settings().upload_dir).resolve()


def storage_target(storage_key: str) -> Path:
    """Resolve one key under the root; any escape is a client error."""
    base = upload_base()
    target = (base / storage_key).resolve()
    if target == base or not target.is_relative_to(base):
        raise InvalidStorageKey("storage key resolves outside the upload base")
    return target


def build_storage_key(org_id: uuid.UUID, suffix: str) -> tuple[str, Path]:
    """Build `org_id/32hex.ext`, then check both the shape and the target."""
    storage_key = f"{org_id}/{uuid.uuid4().hex}{suffix}"
    if not STORAGE_KEY_RE.fullmatch(storage_key):
        raise InvalidStorageKey("storage key does not match the required layout")
    return storage_key, storage_target(storage_key)


def _intake(
    channel: Channel, data: bytes, allowed: tuple[str, ...] | None
) -> dict[str, object]:
    """Sniff, cap and key one document; the shared gate for every upload."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadTooLarge("document exceeds the 10 MiB limit")
    sniffed = sniff_magic(data)
    if sniffed is None:
        raise UnsupportedMedia("document must be a PDF, PNG, JPEG or ZIP file")
    suffix, content_type = sniffed
    if allowed is not None and suffix not in allowed:
        raise UnsupportedMedia(f"document must be one of {', '.join(allowed)}")
    storage_key, _target = build_storage_key(channel.org_id, suffix)
    return {
        "storage_key": storage_key,
        "sha256": hashlib.sha256(data).hexdigest(),
        "byte_size": len(data),
        "content_type": content_type,
    }


def store_license_upload(
    session: Session, channel: Channel, data: bytes
) -> dict[str, object]:
    """Validate one licence upload and persist metadata only (key + SHA-256)."""
    stored = _intake(channel, data, None)
    channel.license_file_key = str(stored["storage_key"])
    channel.license_sha256 = str(stored["sha256"])
    channel.license_byte_size = int(stored["byte_size"])  # type: ignore[arg-type]
    channel.license_content_type = str(stored["content_type"])
    session.commit()
    return stored


def store_agreement_upload(channel: Channel, data: bytes) -> dict[str, object]:
    """Accept only a PDF for the signed agreement; return key + digest."""
    return _intake(channel, data, (".pdf",))


def sniff_magic(data: bytes) -> tuple[str, str] | None:
    """Return (suffix, media type) for a supported document, else None."""
    for magic, suffix, content_type in MAGIC_TYPES:
        if data.startswith(magic):
            return suffix, content_type
    return None