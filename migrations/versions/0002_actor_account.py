"""actor accounts: server-side role and HMAC secret for signed requests"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_actor_account"
down_revision = "0001_channel_registry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ref_actor",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("secret", sa.String(128), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor_id", name="uq_ref_actor_actor_id"),
        sa.CheckConstraint(
            "role IN ('channel_manager','staff','org_admin')",
            name="ck_ref_actor_role",
        ),
    )
    op.create_index("ix_ref_actor_role", "ref_actor", ["role"])


def downgrade() -> None:
    op.drop_index("ix_ref_actor_role", table_name="ref_actor")
    op.drop_table("ref_actor")
