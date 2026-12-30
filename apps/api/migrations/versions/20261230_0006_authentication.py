"""Add users, sessions, audit events and per-user ownership.

Revision ID: 20261230_0006
Revises: 20261230_0005

Existing rows keep NULL ownership. They are historical (created before accounts
existed), are visible to reviewers and administrators only, and their original
reviewer strings (e.g. 'local-development-reviewer') are preserved as audit history.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261230_0006"
down_revision = "20261230_0005"
branch_labels = None
depends_on = None

JSON_VALUE = sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="user"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("password_changed_at", sa.DateTime(timezone=True)),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("role IN ('user', 'reviewer', 'admin')", name="ck_users_role"),
        sa.CheckConstraint("email = lower(email) AND length(trim(email)) > 3", name="ck_users_email_normalised"),
        sa.CheckConstraint("failed_login_count >= 0", name="ck_users_failed_logins"),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("user_agent", sa.String(300)),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(64)),
        sa.Column("target_id", sa.String(64)),
        sa.Column("detail", JSON_VALUE),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_events_actor_user_id", "audit_events", ["actor_user_id"])
    op.create_index("ix_audit_events_type_created", "audit_events", ["event_type", "created_at"])

    op.add_column("source_references", sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")))
    op.create_index("ix_source_references_owner_user_id", "source_references", ["owner_user_id"])
    op.add_column("extraction_runs", sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")))
    op.create_index("ix_extraction_runs_owner_user_id", "extraction_runs", ["owner_user_id"])
    op.add_column("field_records", sa.Column("reviewer_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")))
    op.add_column("review_events", sa.Column("reviewer_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")))
    op.create_index("ix_review_events_reviewer_user_id", "review_events", ["reviewer_user_id"])
    op.add_column("review_events", sa.Column("reviewer_role", sa.String(16)))


def downgrade() -> None:
    op.drop_column("review_events", "reviewer_role")
    op.drop_index("ix_review_events_reviewer_user_id", table_name="review_events")
    op.drop_column("review_events", "reviewer_user_id")
    op.drop_column("field_records", "reviewer_user_id")
    op.drop_index("ix_extraction_runs_owner_user_id", table_name="extraction_runs")
    op.drop_column("extraction_runs", "owner_user_id")
    op.drop_index("ix_source_references_owner_user_id", table_name="source_references")
    op.drop_column("source_references", "owner_user_id")
    op.drop_index("ix_audit_events_type_created", table_name="audit_events")
    op.drop_index("ix_audit_events_actor_user_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_table("users")
