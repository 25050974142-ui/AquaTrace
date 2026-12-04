"""Add source photos and notification logs.

Revision ID: e8f41c7b9d20
Revises: d7ffc5bcf333
Create Date: 2026-12-04
"""

from alembic import op
import sqlalchemy as sa


revision = "e8f41c7b9d20"
down_revision = "d7ffc5bcf333"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "water_sources",
        sa.Column("foto_path", sa.String(length=255), nullable=True),
    )
    op.create_table(
        "notification_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email', 'webhook')",
            name="ck_notification_logs_channel",
        ),
        sa.CheckConstraint(
            "status IN ('in_app', 'dry_run', 'sent', 'failed')",
            name="ck_notification_logs_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notification_logs_user_read_created",
        "notification_logs",
        ["user_id", "is_read", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notification_logs_event_created",
        "notification_logs",
        ["event_type", "created_at"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_notification_logs_event_created", table_name="notification_logs"
    )
    op.drop_index(
        "ix_notification_logs_user_read_created", table_name="notification_logs"
    )
    op.drop_table("notification_logs")
    op.drop_column("water_sources", "foto_path")
