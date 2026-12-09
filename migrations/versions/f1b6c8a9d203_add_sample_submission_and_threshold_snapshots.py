"""Add sample submission keys and result threshold snapshots.

Revision ID: f1b6c8a9d203
Revises: aa72cb5163b1
"""

from alembic import op
import sqlalchemy as sa


revision = "f1b6c8a9d203"
down_revision = "aa72cb5163b1"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("samples"):
        columns = {
            column["name"] for column in inspector.get_columns("samples")
        }
        unique_constraints = inspector.get_unique_constraints("samples")
        indexes = inspector.get_indexes("samples")
        submission_key_unique = any(
            constraint.get("name") == "uq_samples_submission_key"
            or constraint.get("column_names") == ["submission_key"]
            for constraint in unique_constraints
        ) or any(
            index.get("unique")
            and index.get("column_names") == ["submission_key"]
            for index in indexes
        )
        needs_submission_key = "submission_key" not in columns
        needs_unique_constraint = not submission_key_unique
        if needs_submission_key or needs_unique_constraint:
            with op.batch_alter_table("samples") as batch_op:
                if needs_submission_key:
                    batch_op.add_column(
                        sa.Column("submission_key", sa.String(length=36))
                    )
                if needs_unique_constraint:
                    batch_op.create_unique_constraint(
                        "uq_samples_submission_key", ["submission_key"]
                    )

    inspector = sa.inspect(bind)
    if inspector.has_table("test_results"):
        columns = {
            column["name"]
            for column in inspector.get_columns("test_results")
        }
        foreign_keys = inspector.get_foreign_keys("test_results")
        threshold_config_fk = any(
            foreign_key.get("name") == "fk_test_results_threshold_config_id"
            or (
                foreign_key.get("constrained_columns") == ["threshold_config_id"]
                and foreign_key.get("referred_table")
                == "diagnosis_threshold_configs"
            )
            for foreign_key in foreign_keys
        )
        indexes = inspector.get_indexes("test_results")
        threshold_config_index = any(
            index.get("name") == "ix_test_results_threshold_config"
            or index.get("column_names") == ["threshold_config_id"]
            for index in indexes
        )
        needs_threshold_config_id = "threshold_config_id" not in columns
        needs_foreign_key = not threshold_config_fk
        needs_index = not threshold_config_index
        if any((needs_threshold_config_id, needs_foreign_key, needs_index)):
            with op.batch_alter_table("test_results") as batch_op:
                if needs_threshold_config_id:
                    batch_op.add_column(
                        sa.Column("threshold_config_id", sa.Integer())
                    )
                if needs_foreign_key:
                    batch_op.create_foreign_key(
                        "fk_test_results_threshold_config_id",
                        "diagnosis_threshold_configs",
                        ["threshold_config_id"],
                        ["id"],
                        ondelete="SET NULL",
                    )
                if needs_index:
                    batch_op.create_index(
                        "ix_test_results_threshold_config",
                        ["threshold_config_id"],
                    )


def downgrade():
    with op.batch_alter_table("test_results") as batch_op:
        batch_op.drop_index("ix_test_results_threshold_config")
        batch_op.drop_constraint(
            "fk_test_results_threshold_config_id", type_="foreignkey"
        )
        batch_op.drop_column("threshold_config_id")

    with op.batch_alter_table("samples") as batch_op:
        batch_op.drop_constraint("uq_samples_submission_key", type_="unique")
        batch_op.drop_column("submission_key")
