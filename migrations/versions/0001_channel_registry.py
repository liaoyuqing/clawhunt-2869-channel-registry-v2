"""channel registry: channels, agreements, qualification reviews, audit, reminders"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_channel_registry"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ref_channel",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_no", sa.String(32), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("partner_type", sa.String(32), nullable=False),
        sa.Column("uscc", sa.String(18), nullable=False),
        sa.Column("contact_name", sa.String(64), nullable=False),
        sa.Column("contact_phone", sa.String(32), nullable=False),
        sa.Column("intent_note", sa.Text(), nullable=False),
        sa.Column("license_file_key", sa.String(256), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("owner_staff_id", sa.String(64), nullable=True),
        sa.Column("settle_after_termination", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("terminated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("channel_no", name="uq_ref_channel_no"),
        sa.UniqueConstraint("uscc", name="uq_ref_channel_uscc"),
        sa.CheckConstraint(
            "status IN ('pending_review','active','suspended','rejected','terminated')",
            name="ck_ref_channel_status",
        ),
        sa.CheckConstraint(
            "partner_type IN ('agency','referrer','platform','media')",
            name="ck_ref_channel_partner_type",
        ),
    )
    op.create_index("ix_ref_channel_status", "ref_channel", ["status"])
    op.create_index("ix_ref_channel_owner", "ref_channel", ["owner_staff_id"])

    op.create_table(
        "ref_channel_agreement",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("file_key", sa.String(256), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=False),
        sa.Column("signed_on", sa.Date(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["channel_id"], ["ref_channel.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("channel_id", name="uq_ref_agreement_channel"),
        sa.CheckConstraint("valid_to >= valid_from", name="ck_ref_agreement_range"),
    )

    op.create_table(
        "ref_channel_qualification_review",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("review_round", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("reviewer_id", sa.String(64), nullable=False),
        sa.Column("license_file_key", sa.String(256), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["channel_id"], ["ref_channel.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ref_qual_channel", "ref_channel_qualification_review", ["channel_id"])

    op.create_table(
        "ref_channel_audit_log",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("from_status", sa.String(24), nullable=True),
        sa.Column("to_status", sa.String(24), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("actor_role", sa.String(32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["channel_id"], ["ref_channel.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ref_audit_channel", "ref_channel_audit_log", ["channel_id", "occurred_at"]
    )

    op.create_table(
        "ref_channel_reminder",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("staff_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("sent_on", sa.Date(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["channel_id"], ["ref_channel.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("channel_id", "kind", "due_date", name="uq_ref_reminder_daily"),
    )


def downgrade() -> None:
    op.drop_table("ref_channel_reminder")
    op.drop_index("ix_ref_audit_channel", table_name="ref_channel_audit_log")
    op.drop_table("ref_channel_audit_log")
    op.drop_index("ix_ref_qual_channel", table_name="ref_channel_qualification_review")
    op.drop_table("ref_channel_qualification_review")
    op.drop_table("ref_channel_agreement")
    op.drop_index("ix_ref_channel_owner", table_name="ref_channel")
    op.drop_index("ix_ref_channel_status", table_name="ref_channel")
    op.drop_table("ref_channel")