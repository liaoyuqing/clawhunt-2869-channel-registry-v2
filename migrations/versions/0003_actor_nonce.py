"""actor nonces and secret rotation timestamp"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_actor_nonce"
down_revision = "0002_actor_account"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ref_actor", sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "ref_actor_nonce",
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("signature"),
    )
    op.create_index("ix_ref_actor_nonce_seen_at", "ref_actor_nonce", ["seen_at"])


def downgrade() -> None:
    op.drop_index("ix_ref_actor_nonce_seen_at", table_name="ref_actor_nonce")
    op.drop_table("ref_actor_nonce")
    op.drop_column("ref_actor", "rotated_at")
