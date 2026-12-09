"""idempotent nonce replay: store body hash and the first response."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_nonce_idempotency"
down_revision = "0006_audit_request_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ref_actor_nonce") as batch:
        batch.add_column(sa.Column("nonce", sa.String(64), nullable=True))
        batch.add_column(sa.Column("body_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("response_status", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("response_body", sa.Text(), nullable=True))
    op.execute("UPDATE ref_actor_nonce SET nonce = '', body_hash = '' WHERE nonce IS NULL")
    with op.batch_alter_table("ref_actor_nonce") as batch:
        batch.alter_column("nonce", nullable=False)
        batch.alter_column("body_hash", nullable=False)
    op.create_index("ix_ref_actor_nonce_actor_nonce", "ref_actor_nonce", ["actor_id", "nonce"])


def downgrade() -> None:
    op.drop_index("ix_ref_actor_nonce_actor_nonce", table_name="ref_actor_nonce")
    with op.batch_alter_table("ref_actor_nonce") as batch:
        batch.drop_column("response_body")
        batch.drop_column("response_status")
        batch.drop_column("body_hash")
        batch.drop_column("nonce")
