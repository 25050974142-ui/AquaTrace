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
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("system_audit_logs"):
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

    inspector = sa.inspect(bind)
    if inspector.has_table("system_audit_logs"):
        columns = {
            column["name"]
            for column in inspector.get_columns("system_audit_logs")
        }
        indexes = {
            index.get("name"): index
            for index in inspector.get_indexes("system_audit_logs")
        }
        required_indexes = (
            ("ix_system_audit_logs_created", ["created_at", "id"]),
            ("ix_system_audit_logs_actor_created", ["actor_id", "created_at"]),
            ("ix_system_audit_logs_entity", ["entity_type", "entity_id"]),
        )
        for name, index_columns in required_indexes:
            index_exists = any(
                existing_name == name
                or index.get("column_names") == index_columns
                for existing_name, index in indexes.items()
            )
            if not index_exists and set(index_columns) <= columns:
                op.create_index(name, "system_audit_logs", index_columns)
                indexes[name] = {"column_names": index_columns}


def downgrade():
    op.drop_index("ix_system_audit_logs_entity", table_name="system_audit_logs")
    op.drop_index(
        "ix_system_audit_logs_actor_created", table_name="system_audit_logs"
    )
    op.drop_index("ix_system_audit_logs_created", table_name="system_audit_logs")
    op.drop_table("system_audit_logs")
