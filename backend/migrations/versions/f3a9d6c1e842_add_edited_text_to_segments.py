"""add edited text to segments

Revision ID: f3a9d6c1e842
Revises: e5c81a3f7d20
Create Date: 2026-12-28 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f3a9d6c1e842"
down_revision: str | None = "e5c81a3f7d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("segments", sa.Column("edited_text", sa.Text(), nullable=True))
    op.add_column("segments", sa.Column("edited_words", postgresql.JSONB(), nullable=True))
    # A constant default does not rewrite the table, so this is quick on a full one too.
    op.add_column(
        "segments", sa.Column("version", sa.Integer(), server_default="1", nullable=False)
    )
    op.create_check_constraint(
        op.f("ck_segments_edited"),
        "segments",
        "(edited_text IS NULL) = (edited_words IS NULL)",
    )


def downgrade() -> None:
    """Loses the corrections. The original text stays."""
    op.drop_constraint(op.f("ck_segments_edited"), "segments", type_="check")
    op.drop_column("segments", "version")
    op.drop_column("segments", "edited_words")
    op.drop_column("segments", "edited_text")
