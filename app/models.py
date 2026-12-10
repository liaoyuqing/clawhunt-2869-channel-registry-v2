from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

CHANNEL_STATUSES = ("pending_review", "active", "suspended", "rejected", "terminated")
PARTNER_TYPES = ("agency", "referrer", "platform", "media")


class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Channel(TimestampMixin, Base):
    __tablename__ = "ref_channel"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_review','active','suspended','rejected','terminated')",
            name="ck_ref_channel_status",
        ),
        CheckConstraint(
            "partner_type IN ('agency','referrer','platform','media')",
            name="ck_ref_channel_partner_type",
        ),
        CheckConstraint(
            "uscc = upper(uscc) AND length(uscc) = 18",
            name="ck_ref_channel_uscc_charset",
        ),
        Index("ix_ref_channel_status", "status"),
        Index("ix_ref_channel_owner", "owner_staff_id"),
        Index(
            "uq_channel_uscc_active",
            "uscc",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    channel_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    partner_type: Mapped[str] = mapped_column(String(32), nullable=False)
    uscc: Mapped[str] = mapped_column(String(18), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(64), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    intent_note: Mapped[str] = mapped_column(Text, nullable=False)
    license_file_key: Mapped[str] = mapped_column(String(256), nullable=False)
    license_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    license_byte_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    license_content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending_review")
    owner_staff_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    settle_after_termination: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    terminated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChannelAgreement(TimestampMixin, Base):
    __tablename__ = "ref_channel_agreement"
    __table_args__ = (
        CheckConstraint("valid_to >= valid_from", name="ck_ref_agreement_range"),
        UniqueConstraint("channel_id", name="uq_ref_agreement_channel"),
    )

    channel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ref_channel.id"), nullable=False
    )
    file_key: Mapped[str] = mapped_column(String(256), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    signed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class ChannelQualificationReview(TimestampMixin, Base):
    __tablename__ = "ref_channel_qualification_review"
    __table_args__ = (Index("ix_ref_qual_channel", "channel_id"),)

    channel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ref_channel.id"), nullable=False
    )
    review_round: Mapped[int] = mapped_column(nullable=False, default=1)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    license_file_key: Mapped[str] = mapped_column(String(256), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ChannelAuditLog(TimestampMixin, Base):
    __tablename__ = "ref_channel_audit_log"
    __table_args__ = (Index("ix_ref_audit_channel", "channel_id", "occurred_at"),)

    channel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ref_channel.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ChannelReminder(TimestampMixin, Base):
    __tablename__ = "channel_reminders"
    __table_args__ = (
        UniqueConstraint("channel_id", "kind", "due_date", name="uq_channel_reminder_window"),
    )

    channel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ref_channel.id"), nullable=False
    )
    staff_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    sent_on: Mapped[date] = mapped_column(Date, nullable=False)


class ActorAccount(TimestampMixin, Base):
    """Server-side identity: the role lives here, never in request headers."""

    __tablename__ = "ref_actor"
    __table_args__ = (UniqueConstraint("actor_id", name="uq_ref_actor_actor_id"),)

    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class ActorKey(Base):
    """Opaque signing keys; rotating one retires the previous row."""

    __tablename__ = "ref_actor_key"
    __table_args__ = (Index("ix_ref_actor_key_actor", "actor_id"),)

    key_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    secret_value: Mapped[str] = mapped_column("secret", String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ActorNonce(Base):
    """Idempotency record: same nonce+body replays the stored response."""

    __tablename__ = "ref_actor_nonce"
    __table_args__ = (
        UniqueConstraint("actor_id", "nonce", name="uq_ref_actor_nonce_actor_nonce"),
    )

    signature: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    body_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
