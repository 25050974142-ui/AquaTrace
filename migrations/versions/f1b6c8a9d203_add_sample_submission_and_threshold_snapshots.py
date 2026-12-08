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
    with op.batch_alter_table("samples") as batch_op:
        batch_op.add_column(sa.Column("submission_key", sa.String(length=36)))
        batch_op.create_unique_constraint(
            "uq_samples_submission_key", ["submission_key"]
        )

    with op.batch_alter_table("test_results") as batch_op:
        batch_op.add_column(sa.Column("threshold_config_id", sa.Integer()))
        batch_op.create_foreign_key(
            "fk_test_results_threshold_config_id",
            "diagnosis_threshold_configs",
            ["threshold_config_id"],
            ["id"],
            ondelete="SET NULL",
        )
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
