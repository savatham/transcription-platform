"""add minutes entries

Revision ID: d92b6f0c4e18
Revises: c3f81d5e9a27
Create Date: 2026-12-29 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d92b6f0c4e18"
down_revision: str | None = "c3f81d5e9a27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "minutes_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("transcription_id", sa.Uuid(), nullable=True),
        sa.Column("media_file_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reason IN ('free', 'test_payment', 'transcription', 'returned')",
            name=op.f("ck_minutes_entries_reason"),
        ),
        sa.CheckConstraint(
            "minutes <> 0 AND (reason = 'transcription') = (minutes < 0)",
            name=op.f("ck_minutes_entries_minutes"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_minutes_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["media_file_id"],
            ["media_files.id"],
            name=op.f("fk_minutes_entries_media_file_id_media_files"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_minutes_entries")),
    )
    op.create_index(
        "ix_minutes_entries_user_id_created_at", "minutes_entries", ["user_id", "created_at"]
    )
    op.create_index("ix_minutes_entries_created_at", "minutes_entries", ["created_at"])
    op.create_index("ix_minutes_entries_transcription_id", "minutes_entries", ["transcription_id"])
    op.create_index(
        "uq_minutes_entries_free",
        "minutes_entries",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("reason = 'free'"),
    )


def downgrade() -> None:
    """Loses all balances. After upgrading again, everybody has their free minutes once more."""
    op.drop_table("minutes_entries")
