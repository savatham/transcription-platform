"""create jobs and check files

Revision ID: b81f5d0c7e36
Revises: 7c2e9b41f0da
Create Date: 2026-12-25 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b81f5d0c7e36"
down_revision: str | None = "7c2e9b41f0da"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("run_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
        sa.UniqueConstraint("kind", "subject_id", name=op.f("uq_jobs_kind_subject_id")),
    )
    op.create_index(op.f("ix_jobs_run_after"), "jobs", ["run_after"], unique=False)

    op.add_column(
        "media_files", sa.Column("status", sa.Text(), nullable=False, server_default="uploading")
    )
    op.add_column("media_files", sa.Column("problem", sa.Text(), nullable=True))
    op.add_column("media_files", sa.Column("duration_seconds", sa.Double(), nullable=True))
    op.add_column("media_files", sa.Column("prepared_key", sa.Text(), nullable=True))
    # Files uploaded before this existed are checked now.
    op.execute("UPDATE media_files SET status = 'checking' WHERE uploaded_at IS NOT NULL")
    op.execute(
        "INSERT INTO jobs (id, kind, subject_id, run_after, attempts, created_at, updated_at)"
        " SELECT gen_random_uuid(), 'prepare_media', id, now(), 0, now(), now()"
        " FROM media_files WHERE status = 'checking'"
    )
    op.create_check_constraint(
        op.f("ck_media_files_status"),
        "media_files",
        "status IN ('uploading', 'checking', 'ready', 'refused')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_media_files_status"), "media_files", type_="check")
    op.drop_column("media_files", "prepared_key")
    op.drop_column("media_files", "duration_seconds")
    op.drop_column("media_files", "problem")
    op.drop_column("media_files", "status")
    op.drop_index(op.f("ix_jobs_run_after"), table_name="jobs")
    op.drop_table("jobs")
