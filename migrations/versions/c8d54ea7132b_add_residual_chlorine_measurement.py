"""Add residual chlorine to lab results and diagnosis thresholds.

Revision ID: c8d54ea7132b
Revises: f42a9d817c36
"""

from alembic import op
import sqlalchemy as sa


revision = "c8d54ea7132b"
down_revision = "f42a9d817c36"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("test_results") as batch_op:
        batch_op.add_column(sa.Column("sisa_klorin_mgl", sa.Float(), nullable=True))
        batch_op.create_check_constraint(
            "ck_results_residual_chlorine",
            "sisa_klorin_mgl IS NULL OR "
            "(sisa_klorin_mgl >= 0 AND sisa_klorin_mgl <= 5)",
        )

    with op.batch_alter_table("diagnosis_threshold_configs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "sisa_klorin_min_mgl",
                sa.Float(),
                server_default=sa.text("0.2"),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "sisa_klorin_max_mgl",
                sa.Float(),
                server_default=sa.text("0.5"),
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_thresholds_residual_chlorine_range",
            "sisa_klorin_min_mgl >= 0 AND sisa_klorin_max_mgl <= 5 "
            "AND sisa_klorin_min_mgl <= sisa_klorin_max_mgl",
        )


def downgrade():
    with op.batch_alter_table("diagnosis_threshold_configs") as batch_op:
        batch_op.drop_constraint(
            "ck_thresholds_residual_chlorine_range", type_="check"
        )
        batch_op.drop_column("sisa_klorin_max_mgl")
        batch_op.drop_column("sisa_klorin_min_mgl")

    with op.batch_alter_table("test_results") as batch_op:
        batch_op.drop_constraint("ck_results_residual_chlorine", type_="check")
        batch_op.drop_column("sisa_klorin_mgl")
