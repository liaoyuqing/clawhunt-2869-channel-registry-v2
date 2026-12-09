"""licence upload metadata and one nonce per actor"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_upload_nonce_unique"
down_revision = "0007_nonce_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ref_channel") as batch:
        batch.add_column(sa.Column("license_sha256", sa.String(64), nullable=True))
        batch.add_column(sa.Column("license_byte_size", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("license_content_type", sa.String(128), nullable=True))
    op.drop_index("ix_ref_actor_nonce_actor_nonce", table_name="ref_actor_nonce")
    with op.batch_alter_table("ref_actor_nonce") as batch:
        batch.create_unique_constraint(
            "uq_ref_actor_nonce_actor_nonce", ["actor_id", "nonce"]
        )


def downgrade() -> None:
    with op.batch_alter_table("ref_actor_nonce") as batch:
        batch.drop_constraint("uq_ref_actor_nonce_actor_nonce", type_="unique")
    op.create_index(
        "ix_ref_actor_nonce_actor_nonce", "ref_actor_nonce", ["actor_id", "nonce"]
    )
    with op.batch_alter_table("ref_channel") as batch:
        batch.drop_column("license_content_type")
        batch.drop_column("license_byte_size")
        batch.drop_column("license_sha256")