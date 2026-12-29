"""add paragraphs, and move the corrections there

Revision ID: c3f81d5e9a27
Revises: a7c4e19b52d8
Create Date: 2026-12-29 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3f81d5e9a27"
down_revision: str | None = "a7c4e19b52d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "transcriptions",
        sa.Column("text_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "paragraphs",
        sa.Column("transcription_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.Integer(), nullable=False),
        sa.Column("words", postgresql.JSONB(), nullable=False),
        sa.Column("start_seconds", sa.Double(), nullable=False),
        sa.Column("end_seconds", sa.Double(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_removed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("changed_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["transcription_id"],
            ["transcriptions.id"],
            name=op.f("fk_paragraphs_transcription_id_transcriptions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"],
            ["users.id"],
            name=op.f("fk_paragraphs_changed_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("transcription_id", "id", name=op.f("pk_paragraphs")),
    )
    # Every paragraph of each corrected transcript. So far, only owners could correct anything.
    op.execute(
        """
        INSERT INTO paragraphs (
            transcription_id, id, position, speaker, words, start_seconds, end_seconds, version,
            changed_by, created_at, updated_at
        )
        SELECT
            s.transcription_id, s.id, s.position, s.speaker,
            CASE
                WHEN s.edited_text IS NOT NULL THEN s.edited_words
                WHEN s.words = '[]' AND s.text <> '' THEN jsonb_build_array(jsonb_build_object(
                    'text', s.text, 'start', s.start_seconds, 'end', s.end_seconds))
                ELSE s.words
            END,
            s.start_seconds, s.end_seconds, 1,
            CASE WHEN s.edited_text IS NOT NULL THEN f.owner_id END,
            s.created_at, s.updated_at
        FROM segments s
        JOIN transcriptions t ON t.id = s.transcription_id
        JOIN media_files f ON f.id = t.media_file_id
        WHERE EXISTS (
            SELECT 1 FROM segments e
            WHERE e.transcription_id = s.transcription_id AND e.edited_text IS NOT NULL
        )
        """
    )
    op.execute(
        "UPDATE transcriptions t SET text_version = 1"
        " WHERE EXISTS (SELECT 1 FROM paragraphs p WHERE p.transcription_id = t.id)"
    )


def downgrade() -> None:
    """Loses the corrections made since the upgrade. Older ones are still in `segments`."""
    op.drop_table("paragraphs")
    op.drop_column("transcriptions", "text_version")
