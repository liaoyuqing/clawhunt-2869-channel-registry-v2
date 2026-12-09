"""agreement version for optimistic concurrency"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_agreement_version"
down_revision = "0004_actor_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ref_channel_agreement") as batch:
        batch.add_column(
            sa.Column("version", sa.Integer(), nullable=False, server_default="1")
        )


def downgrade() -> None:
    with op.batch_alter_table("ref_channel_agreement") as batch:
        batch.drop_column("version")