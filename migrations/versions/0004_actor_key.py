"""actor keys rotation table; removes the inline secret"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_actor_key"
down_revision = "0003_actor_nonce"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ref_actor_key",
        sa.Column("key_id", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("secret", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("key_id"),
    )
    op.create_index("ix_ref_actor_key_actor", "ref_actor_key", ["actor_id"])
    op.execute(
        "INSERT INTO ref_actor_key (key_id, actor_id, secret, created_at) "
        "SELECT 'legacy-' || actor_id, actor_id, secret, created_at FROM ref_actor"
    )
    with op.batch_alter_table("ref_actor") as batch:
        batch.drop_column("rotated_at")
        batch.drop_column("secret")


def downgrade() -> None:
    with op.batch_alter_table("ref_actor") as batch:
        batch.add_column(sa.Column("secret", sa.String(128), nullable=True))
        batch.add_column(sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE ref_actor SET secret = ("
        "SELECT k.secret FROM ref_actor_key k WHERE k.actor_id = ref_actor.actor_id "
        "AND k.retired_at IS NULL ORDER BY k.created_at DESC LIMIT 1)"
    )
    op.drop_index("ix_ref_actor_key_actor", table_name="ref_actor_key")
    op.drop_table("ref_actor_key")
