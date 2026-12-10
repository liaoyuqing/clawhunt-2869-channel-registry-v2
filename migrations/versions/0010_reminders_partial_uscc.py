"""30-day reminder table and a partial unique USCC index"""

from __future__ import annotations

from alembic import op

revision = "0010_reminders_partial_uscc"
down_revision = "0009_uscc_charset_check"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("ref_channel_reminder", "channel_reminders")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE ref_channel DROP CONSTRAINT IF EXISTS uq_ref_channel_uscc")
    op.execute("CREATE UNIQUE INDEX uq_channel_uscc_active ON ref_channel (uscc) WHERE deleted_at IS NULL")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_channel_uscc_active")
    op.rename_table("channel_reminders", "ref_channel_reminder")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE ref_channel ADD CONSTRAINT uq_ref_channel_uscc UNIQUE (uscc)"
        )
