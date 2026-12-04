"""Add water-quality master parameters and production provenance defaults.

Revision ID: f42a9d817c36
Revises: e8f41c7b9d20
"""

from alembic import op
import sqlalchemy as sa


revision = "f42a9d817c36"
down_revision = "e8f41c7b9d20"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "water_quality_parameters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("minimum", sa.Float(), nullable=True),
        sa.Column("maximum", sa.Float(), nullable=True),
        sa.Column("reference", sa.String(length=255), nullable=False),
        sa.CheckConstraint(
            "minimum IS NULL OR minimum >= 0",
            name="ck_water_quality_parameters_minimum",
        ),
        sa.CheckConstraint(
            "maximum IS NULL OR maximum >= 0",
            name="ck_water_quality_parameters_maximum",
        ),
        sa.CheckConstraint(
            "minimum IS NULL OR maximum IS NULL OR minimum <= maximum",
            name="ck_water_quality_parameters_range",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    with op.batch_alter_table("water_sources") as batch_op:
        batch_op.drop_constraint("ck_water_sources_sumber_data", type_="check")
        batch_op.create_check_constraint(
            "ck_water_sources_sumber_data",
            "sumber_data IN ('osm', 'publikasi', 'resmi', 'laporan', 'simulasi')",
        )
        batch_op.alter_column(
            "sumber_data",
            existing_type=sa.String(length=20),
            server_default="laporan",
        )
        batch_op.alter_column(
            "is_simulated",
            existing_type=sa.Boolean(),
            server_default=sa.text("false"),
        )

    with op.batch_alter_table("river_edges") as batch_op:
        batch_op.drop_constraint("ck_river_edges_sumber_jarak", type_="check")
        batch_op.create_check_constraint(
            "ck_river_edges_sumber_jarak",
            "sumber_jarak IN ('geometri_osm', 'literatur', 'manual', 'simulasi')",
        )
        batch_op.alter_column(
            "sumber_jarak",
            existing_type=sa.String(length=40),
            server_default="manual",
        )
        batch_op.alter_column(
            "terverifikasi",
            existing_type=sa.Boolean(),
            server_default=sa.text("false"),
        )

    with op.batch_alter_table("test_results") as batch_op:
        batch_op.alter_column(
            "sumber_data",
            existing_type=sa.String(length=20),
            server_default="lab",
        )


def downgrade():
    with op.batch_alter_table("test_results") as batch_op:
        batch_op.alter_column(
            "sumber_data",
            existing_type=sa.String(length=20),
            server_default="simulasi",
        )

    with op.batch_alter_table("river_edges") as batch_op:
        batch_op.drop_constraint("ck_river_edges_sumber_jarak", type_="check")
        batch_op.create_check_constraint(
            "ck_river_edges_sumber_jarak",
            "sumber_jarak IN ('geometri_osm', 'literatur', 'simulasi')",
        )
        batch_op.alter_column(
            "sumber_jarak",
            existing_type=sa.String(length=40),
            server_default="simulasi",
        )
        batch_op.alter_column(
            "terverifikasi",
            existing_type=sa.Boolean(),
            server_default=sa.text("false"),
        )

    with op.batch_alter_table("water_sources") as batch_op:
        batch_op.drop_constraint("ck_water_sources_sumber_data", type_="check")
        batch_op.create_check_constraint(
            "ck_water_sources_sumber_data",
            "sumber_data IN ('osm', 'publikasi', 'resmi', 'simulasi')",
        )
        batch_op.alter_column(
            "sumber_data",
            existing_type=sa.String(length=20),
            server_default="simulasi",
        )
        batch_op.alter_column(
            "is_simulated",
            existing_type=sa.Boolean(),
            server_default=sa.text("true"),
        )

    op.drop_table("water_quality_parameters")
