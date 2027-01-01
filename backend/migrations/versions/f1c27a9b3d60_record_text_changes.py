"""record who changed the text in the history of a file

Revision ID: f1c27a9b3d60
Revises: e5a83d1f7c46
Create Date: 2026-12-31 11:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1c27a9b3d60"
down_revision: str | None = "e5a83d1f7c46"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTION = "ck_file_events_action"
ACCESS = "ck_file_events_access"


def upgrade() -> None:
    op.alter_column("file_events", "email", existing_type=sa.Text(), nullable=True)
    op.alter_column("file_events", "role", existing_type=sa.Text(), nullable=True)
    op.drop_constraint(op.f(ACTION), "file_events", type_="check")
    op.create_check_constraint(
        op.f(ACTION),
        "file_events",
        "action IN ('shared', 'changed', 'removed', 'text_changed', 'speakers_named', 'restored')",
    )
    op.create_check_constraint(
        op.f(ACCESS),
        "file_events",
        "CASE WHEN action IN ('shared', 'changed', 'removed')"
        " THEN email IS NOT NULL AND role IS NOT NULL"
        " ELSE email IS NULL AND role IS NULL AND expires_at IS NULL END",
    )


def downgrade() -> None:
    """Loses who changed which text, and when. The older version has no place for it."""
    op.execute("DELETE FROM file_events WHERE action NOT IN ('shared', 'changed', 'removed')")
    op.drop_constraint(op.f(ACCESS), "file_events", type_="check")
    op.drop_constraint(op.f(ACTION), "file_events", type_="check")
    op.create_check_constraint(
        op.f(ACTION), "file_events", "action IN ('shared', 'changed', 'removed')"
    )
    op.alter_column("file_events", "role", existing_type=sa.Text(), nullable=False)
    op.alter_column("file_events", "email", existing_type=sa.Text(), nullable=False)
