"""Add administrative system audit log.

Revision ID: aa72cb5163b1
Revises: c9f4b73e5a10
"""

from alembic import op
import sqlalchemy as sa


revision = "aa72cb5163b1"
down_revision = "c9f4b73e5a10"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "system_audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.String(length=80), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("before_json", sa.Text(), nullable=True),
        sa.Column("after_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_system_audit_logs_created",
        "system_audit_logs",
        ["created_at", "id"],
    )
    op.create_index(
        "ix_system_audit_logs_actor_created",
        "system_audit_logs",
        ["actor_id", "created_at"],
    )
    op.create_index(
        "ix_system_audit_logs_entity",
        "system_audit_logs",
        ["entity_type", "entity_id"],
    )


def downgrade():
    op.drop_index("ix_system_audit_logs_entity", table_name="system_audit_logs")
    op.drop_index(
        "ix_system_audit_logs_actor_created", table_name="system_audit_logs"
    )
    op.drop_index("ix_system_audit_logs_created", table_name="system_audit_logs")
    op.drop_table("system_audit_logs")
