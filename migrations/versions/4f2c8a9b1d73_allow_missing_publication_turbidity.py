"""Allow publication results without a turbidity measurement.

Revision ID: 4f2c8a9b1d73
Revises: b7e5d6c3a901
"""

from alembic import op
import sqlalchemy as sa


revision = "4f2c8a9b1d73"
down_revision = "b7e5d6c3a901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("test_results") as batch_op:
        batch_op.drop_constraint("ck_results_turbidity", type_="check")
        batch_op.alter_column(
            "kekeruhan_ntu",
            existing_type=sa.Float(),
            existing_nullable=False,
            nullable=True,
        )
        batch_op.create_check_constraint(
            "ck_results_turbidity",
            "kekeruhan_ntu IS NULL OR "
            "(kekeruhan_ntu >= 0 AND kekeruhan_ntu <= 1000)",
        )


def downgrade():
    connection = op.get_bind()
    null_count = connection.execute(
        sa.text("SELECT COUNT(*) FROM test_results WHERE kekeruhan_ntu IS NULL")
    ).scalar_one()
    if null_count:
        raise RuntimeError(
            "Downgrade dibatalkan: test_results memiliki "
            f"{null_count} nilai kekeruhan NULL."
        )

    with op.batch_alter_table("test_results") as batch_op:
        batch_op.drop_constraint("ck_results_turbidity", type_="check")
        batch_op.alter_column(
            "kekeruhan_ntu",
            existing_type=sa.Float(),
            existing_nullable=True,
            nullable=False,
        )
        batch_op.create_check_constraint(
            "ck_results_turbidity",
            "kekeruhan_ntu >= 0 AND kekeruhan_ntu <= 1000",
        )
