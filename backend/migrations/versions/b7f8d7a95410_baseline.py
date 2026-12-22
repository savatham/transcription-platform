"""Baseline: an empty starting point. Tables arrive with the features that need them.

Revision ID: b7f8d7a95410
Revises:
Create Date: 2026-12-22 22:44:17.537138
"""

from collections.abc import Sequence

revision: str = "b7f8d7a95410"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
