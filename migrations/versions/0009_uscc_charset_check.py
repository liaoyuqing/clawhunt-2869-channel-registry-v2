"""enforce a canonical uppercase 18-character USCC at the database layer"""

from __future__ import annotations

from alembic import op

revision = "0009_uscc_charset_check"
down_revision = "0008_upload_nonce_unique"
branch_labels = None
depends_on = None


def _expression() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "uscc ~ '^[0-9A-HJ-NP-RT-UW-Y]{18}$'"
    return "uscc = upper(uscc) AND length(uscc) = 18"


def upgrade() -> None:
    with op.batch_alter_table("ref_channel") as batch:
        batch.create_check_constraint("ck_ref_channel_uscc_charset", _expression())


def downgrade() -> None:
    with op.batch_alter_table("ref_channel") as batch:
        batch.drop_constraint("ck_ref_channel_uscc_charset", type_="check")
