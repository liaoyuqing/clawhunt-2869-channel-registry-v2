"""audit request id"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_audit_request_id"
down_revision = "0005_agreement_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ref_channel_audit_log") as batch:
        batch.add_column(sa.Column("request_id", sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ref_channel_audit_log") as batch:
        batch.drop_column("request_id")

