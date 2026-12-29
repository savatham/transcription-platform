"""add speaker names

Revision ID: a7c4e19b52d8
Revises: f3a9d6c1e842
Create Date: 2026-12-28 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7c4e19b52d8"
down_revision: str | None = "f3a9d6c1e842"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Constant defaults do not rewrite the table, so this is quick on a full one too.
    op.add_column(
        "transcriptions",
        sa.Column("speaker_names", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    op.add_column(
        "transcriptions",
        sa.Column("speakers_version", sa.Integer(), server_default="1", nullable=False),
    )


def downgrade() -> None:
    """Loses the names. The speakers are numbered again."""
    op.drop_column("transcriptions", "speakers_version")
    op.drop_column("transcriptions", "speaker_names")
