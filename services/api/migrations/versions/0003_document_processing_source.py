"""Temporarily retain document bytes for background ingestion."""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE documents ADD COLUMN source_content bytea, "
        "ADD CONSTRAINT documents_source_content_size CHECK "
        "(source_content IS NULL OR octet_length(source_content) = size_bytes)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE documents DROP CONSTRAINT documents_source_content_size, "
        "DROP COLUMN source_content"
    )
