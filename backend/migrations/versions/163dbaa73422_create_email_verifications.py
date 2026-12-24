"""create email verifications

Revision ID: 163dbaa73422
Revises: 4e1023d29d2c
Create Date: 2026-12-24 08:59:23.908209
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "163dbaa73422"
down_revision: str | None = "4e1023d29d2c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("guesses", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_verifications")),
    )
    op.create_index(
        "ix_email_verifications_created_at", "email_verifications", ["created_at"], unique=False
    )
    op.create_index(
        "ix_email_verifications_email_created_at",
        "email_verifications",
        ["email", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_email_verifications_email_created_at", table_name="email_verifications")
    op.drop_index("ix_email_verifications_created_at", table_name="email_verifications")
    op.drop_table("email_verifications")
