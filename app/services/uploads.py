from __future__ import annotations

"""Licence document intake: magic-number sniffing, size cap, metadata only.

The uploaded bytes are hashed and discarded. The row keeps the generated
storage key, the SHA-256 digest, the byte size and the sniffed media type;
it never keeps the document itself.
"""

import hashlib
import uuid

from sqlalchemy.orm import Session

from ..models import Channel
from .errors import UnsupportedMedia, UploadTooLarge

# (magic prefix, key suffix, media type). A declared Content-Type or a file
# extension is never trusted: only the leading bytes decide the document type.
MAGIC_TYPES: tuple[tuple[bytes, str, str], ...] = (
    (b"%PDF-", "pdf", "application/pdf"),
    (b"PK\x03\x04", "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def store_license_upload(
    session: Session, channel: Channel, data: bytes
) -> dict[str, object]:
    """Validate one upload and persist metadata only (key + SHA-256)."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadTooLarge("licence file exceeds the 10 MiB limit")
    sniffed = sniff_magic(data)
    if sniffed is None:
        raise UnsupportedMedia("licence file must be a PDF or DOCX document")
    suffix, content_type = sniffed
    digest = hashlib.sha256(data).hexdigest()
    storage_key = f"licenses/{channel.id}/{uuid.uuid4().hex}.{suffix}"
    channel.license_file_key = storage_key
    channel.license_sha256 = digest
    channel.license_byte_size = len(data)
    channel.license_content_type = content_type
    session.commit()
    return {
        "storage_key": storage_key,
        "sha256": digest,
        "byte_size": len(data),
        "content_type": content_type,
    }


def sniff_magic(data: bytes) -> tuple[str, str] | None:
    """Return (suffix, media type) for a supported document, else None."""
    for magic, suffix, content_type in MAGIC_TYPES:
        if data.startswith(magic):
            return suffix, content_type
    return None