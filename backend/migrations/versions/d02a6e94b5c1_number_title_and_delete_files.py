"""number, title and delete files

Revision ID: d02a6e94b5c1
Revises: b81f5d0c7e36
Create Date: 2026-12-26 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d02a6e94b5c1"
down_revision: str | None = "b81f5d0c7e36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("last_file_number", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("media_files", sa.Column("title", sa.Text(), nullable=True))
    op.add_column("media_files", sa.Column("number", sa.Integer(), nullable=True))
    op.execute("UPDATE media_files SET title = original_filename")
    op.alter_column("media_files", "title", nullable=False)
    # Existing files are numbered in the order they were uploaded.
    op.execute(
        "UPDATE media_files SET number = counted.number FROM ("
        " SELECT id, row_number() OVER (PARTITION BY owner_id ORDER BY uploaded_at, id) AS number"
        " FROM media_files WHERE uploaded_at IS NOT NULL"
        ") AS counted WHERE counted.id = media_files.id"
    )
    op.execute(
        "UPDATE users SET last_file_number = counted.last FROM ("
        " SELECT owner_id, max(number) AS last FROM media_files"
        " WHERE number IS NOT NULL GROUP BY owner_id"
        ") AS counted WHERE counted.owner_id = users.id"
    )
    op.create_unique_constraint(
        op.f("uq_media_files_owner_id_number"), "media_files", ["owner_id", "number"]
    )
    op.drop_constraint(op.f("ck_media_files_status"), "media_files", type_="check")
    op.create_check_constraint(
        op.f("ck_media_files_status"),
        "media_files",
        "status IN ('uploading', 'checking', 'ready', 'refused', 'deleted')",
    )


def downgrade() -> None:
    # The older version cannot finish deleting, so these recordings would be kept forever.
    waiting = "SELECT count(*) FROM media_files WHERE status = 'deleted'"
    if op.get_bind().scalar(sa.text(waiting)):
        raise RuntimeError("Some deleted files are not removed yet. This takes up to 13 hours.")
    op.drop_constraint(op.f("ck_media_files_status"), "media_files", type_="check")
    op.create_check_constraint(
        op.f("ck_media_files_status"),
        "media_files",
        "status IN ('uploading', 'checking', 'ready', 'refused')",
    )
    op.drop_constraint(op.f("uq_media_files_owner_id_number"), "media_files", type_="unique")
    op.drop_column("media_files", "number")
    op.drop_column("media_files", "title")
    op.drop_column("users", "last_file_number")
