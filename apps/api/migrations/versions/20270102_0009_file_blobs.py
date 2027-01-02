"""Label photos in the database, and row-level security on every table.

Revision ID: 20270102_0009
Revises: 20270102_0008

Hosted PostgreSQL such as Supabase also publishes the schema through its own web API.
Row-level security with no policies closes that door; the application connects as the
table owner, which row-level security does not restrict.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270102_0009"
down_revision = "20270102_0008"
branch_labels = None
depends_on = None


def _row_security(action: str) -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        f"""DO $$ DECLARE name text; BEGIN
        FOR name IN SELECT tablename FROM pg_tables WHERE schemaname = current_schema() AND tableowner = current_user LOOP
            EXECUTE format('ALTER TABLE %I {action} ROW LEVEL SECURITY', name);
        END LOOP; END $$"""
    )


def upgrade() -> None:
    op.create_table(
        "file_blobs", sa.Column("key", sa.String(80), primary_key=True), sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    _row_security("ENABLE")


def downgrade() -> None:
    _row_security("DISABLE")
    op.drop_table("file_blobs")
