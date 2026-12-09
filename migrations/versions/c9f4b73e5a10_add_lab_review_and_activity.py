"""Add internal result review and persistent lab activity.

Revision ID: c9f4b73e5a10
Revises: 4f2c8a9b1d73
"""

from alembic import op
import sqlalchemy as sa


revision = "c9f4b73e5a10"
down_revision = "4f2c8a9b1d73"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("test_results"):
        columns = {
            column["name"] for column in inspector.get_columns("test_results")
        }
        checks = {
            constraint.get("name")
            for constraint in inspector.get_check_constraints("test_results")
        }
        foreign_keys = inspector.get_foreign_keys("test_results")
        indexes = inspector.get_indexes("test_results")
        has_reviewed_by_fk = any(
            foreign_key.get("name") == "fk_test_results_reviewed_by_users"
            or (
                foreign_key.get("constrained_columns") == ["reviewed_by"]
                and foreign_key.get("referred_table") == "users"
            )
            for foreign_key in foreign_keys
        )
        review_index_exists = any(
            index.get("name") == "ix_test_results_review_created"
            or index.get("column_names") == ["review_status", "created_at"]
            for index in indexes
        )
        needs_review_status = "review_status" not in columns
        needs_reviewed_by = "reviewed_by" not in columns
        needs_reviewed_at = "reviewed_at" not in columns
        needs_review_note = "review_note" not in columns
        needs_check = "ck_test_results_review_status" not in checks
        needs_fk = not has_reviewed_by_fk
        needs_index = not review_index_exists
        if any(
            (
                needs_review_status,
                needs_reviewed_by,
                needs_reviewed_at,
                needs_review_note,
                needs_check,
                needs_fk,
                needs_index,
            )
        ):
            with op.batch_alter_table("test_results") as batch_op:
                if needs_review_status:
                    batch_op.add_column(
                        sa.Column(
                            "review_status",
                            sa.String(length=32),
                            nullable=False,
                            server_default="menunggu_telaah",
                        )
                    )
                if needs_reviewed_by:
                    batch_op.add_column(
                        sa.Column("reviewed_by", sa.Integer(), nullable=True)
                    )
                if needs_reviewed_at:
                    batch_op.add_column(
                        sa.Column("reviewed_at", sa.DateTime(), nullable=True)
                    )
                if needs_review_note:
                    batch_op.add_column(
                        sa.Column("review_note", sa.Text(), nullable=True)
                    )
                if needs_check:
                    batch_op.create_check_constraint(
                        "ck_test_results_review_status",
                        "review_status IN "
                        "('menunggu_telaah', 'tervalidasi_internal', "
                        "'perlu_pemeriksaan_ulang', 'tidak_perlu_telaah')",
                    )
                if needs_fk:
                    batch_op.create_foreign_key(
                        "fk_test_results_reviewed_by_users",
                        "users",
                        ["reviewed_by"],
                        ["id"],
                        ondelete="SET NULL",
                    )
                if needs_index:
                    batch_op.create_index(
                        "ix_test_results_review_created",
                        ["review_status", "created_at"],
                    )

        columns = {
            column["name"]
            for column in sa.inspect(bind).get_columns("test_results")
        }
        if {"review_status", "sumber_data"} <= columns:
            op.execute(
                "UPDATE test_results SET review_status = 'tidak_perlu_telaah' "
                "WHERE sumber_data = 'publikasi'"
            )

    inspector = sa.inspect(bind)
    if not inspector.has_table("lab_activity_logs"):
        op.create_table(
            "lab_activity_logs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("actor_id", sa.Integer(), nullable=True),
            sa.Column("sample_id", sa.Integer(), nullable=True),
            sa.Column("test_result_id", sa.Integer(), nullable=True),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.CheckConstraint(
                "event_type IN "
                "('sampel_diajukan', 'pemeriksaan_dimulai', 'hasil_disimpan', "
                "'hasil_dikoreksi', 'hasil_dihapus', 'hasil_diurungkan', "
                "'hasil_diteliti')",
                name="ck_lab_activity_logs_event_type",
            ),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(
                ["sample_id"], ["samples.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["test_result_id"], ["test_results.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
        )

    inspector = sa.inspect(bind)
    if inspector.has_table("lab_activity_logs"):
        columns = {
            column["name"]
            for column in inspector.get_columns("lab_activity_logs")
        }
        indexes = {
            index.get("name"): index
            for index in inspector.get_indexes("lab_activity_logs")
        }
        required_indexes = (
            (
                "ix_lab_activity_logs_created",
                ["created_at", "id"],
            ),
            (
                "ix_lab_activity_logs_sample_created",
                ["sample_id", "created_at"],
            ),
            (
                "ix_lab_activity_logs_event_created",
                ["event_type", "created_at"],
            ),
        )
        for name, index_columns in required_indexes:
            index_exists = any(
                existing_name == name
                or index.get("column_names") == index_columns
                for existing_name, index in indexes.items()
            )
            if not index_exists and set(index_columns) <= columns:
                op.create_index(name, "lab_activity_logs", index_columns)
                indexes[name] = {"column_names": index_columns}


def downgrade():
    op.drop_index("ix_lab_activity_logs_event_created", table_name="lab_activity_logs")
    op.drop_index(
        "ix_lab_activity_logs_sample_created", table_name="lab_activity_logs"
    )
    op.drop_index("ix_lab_activity_logs_created", table_name="lab_activity_logs")
    op.drop_table("lab_activity_logs")

    with op.batch_alter_table("test_results") as batch_op:
        batch_op.drop_index("ix_test_results_review_created")
        batch_op.drop_constraint("fk_test_results_reviewed_by_users", type_="foreignkey")
        batch_op.drop_constraint("ck_test_results_review_status", type_="check")
        batch_op.drop_column("review_note")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("reviewed_by")
        batch_op.drop_column("review_status")
