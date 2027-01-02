"""Diet profiles, planned meals, reminders, push subscriptions and reviewed templates.

Revision ID: 20270102_0008
Revises: 20261230_0007

Purely additive: new tables only. Every user-owned table cascades with its user.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20270102_0008"
down_revision = "20261230_0007"
branch_labels = None
depends_on = None

JSON_VALUE = sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def _owner(**options) -> sa.Column:
    return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **options)


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), primary_key=True)


def upgrade() -> None:
    op.create_table(
        "diet_profiles", _owner(primary_key=True), sa.Column("data", JSON_VALUE, nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "diet_meals", _id(), _owner(), sa.Column("day", sa.String(10), nullable=False), sa.Column("slot", sa.String(32), nullable=False),
        sa.Column("time", sa.String(5), nullable=False), sa.Column("title", sa.String(200)), sa.Column("items", JSON_VALUE, nullable=False),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("substituted", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", "day", "slot", name="uq_diet_meals_user_day_slot"),
        sa.CheckConstraint("status IN ('planned', 'completed', 'skipped')", name="ck_diet_meals_status"),
    )
    op.create_index("ix_diet_meals_user_id", "diet_meals", ["user_id"])
    op.create_table("diet_reminder_settings", _owner(primary_key=True), sa.Column("data", JSON_VALUE, nullable=False))
    op.create_table(
        "diet_reminders", _id(), _owner(), sa.Column("key", sa.String(80), nullable=False), sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(200), nullable=False), sa.Column("body", sa.String(400), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False), sa.Column("status", sa.String(16), nullable=False),
        sa.Column("snoozed", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", "key", name="uq_diet_reminders_user_key"),
        sa.CheckConstraint("status IN ('pending', 'sent', 'dismissed', 'missed', 'quiet')", name="ck_diet_reminders_status"),
    )
    op.create_index("ix_diet_reminders_user_id", "diet_reminders", ["user_id"])
    op.create_index("ix_diet_reminders_status_due", "diet_reminders", ["status", "due_at"])
    op.create_table(
        "push_subscriptions", _id(), _owner(), sa.Column("endpoint", sa.String(1000), nullable=False, unique=True),
        sa.Column("p256dh", sa.String(200), nullable=False), sa.Column("auth", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_push_subscriptions_user_id", "push_subscriptions", ["user_id"])
    op.create_table("diet_events", _id(), _owner(), sa.Column("kind", sa.String(16), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_diet_events_user_created", "diet_events", ["user_id", "created_at"])
    op.create_table(
        "diet_templates", _id(), sa.Column("title", sa.String(200), nullable=False), sa.Column("content", sa.Text(), nullable=False),
        sa.Column("professional_name", sa.String(200), nullable=False), sa.Column("qualifications", sa.String(300), nullable=False),
        sa.Column("registration", sa.String(200)), sa.Column("expertise", sa.String(200), nullable=False),
        sa.Column("organisation", sa.String(300)), sa.Column("source", sa.String(500), nullable=False),
        sa.Column("reuse_permission", sa.String(300), nullable=False), sa.Column("reviewed_on", sa.String(10)),
        sa.Column("updated_on", sa.String(10), nullable=False), sa.Column("review_status", sa.String(16), nullable=False),
        sa.CheckConstraint("review_status IN ('unverified', 'verified', 'withdrawn')", name="ck_diet_templates_review"),
    )


def downgrade() -> None:
    for table in ("diet_templates", "diet_events", "push_subscriptions", "diet_reminders", "diet_reminder_settings", "diet_meals", "diet_profiles"):
        op.drop_table(table)
