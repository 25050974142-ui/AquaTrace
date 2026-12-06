"""Add water-source verification status.

Revision ID: b7e5d6c3a901
Revises: c8d54ea7132b
"""

from alembic import op
import sqlalchemy as sa


revision = "b7e5d6c3a901"
down_revision = "c8d54ea7132b"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("water_sources") as batch_op:
        batch_op.add_column(
            sa.Column(
                "status_verifikasi",
                sa.String(length=20),
                server_default="terverifikasi",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_water_sources_status_verifikasi",
            "status_verifikasi IN ('menunggu', 'terverifikasi', 'ditolak')",
        )


def downgrade():
    with op.batch_alter_table("water_sources") as batch_op:
        batch_op.drop_constraint(
            "ck_water_sources_status_verifikasi", type_="check"
        )
        batch_op.drop_column("status_verifikasi")
