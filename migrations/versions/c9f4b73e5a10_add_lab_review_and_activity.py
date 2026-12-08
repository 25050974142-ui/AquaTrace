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
    with op.batch_alter_table("test_results") as batch_op:
        batch_op.add_column(
            sa.Column(
                "review_status",
                sa.String(length=32),
                nullable=False,
                server_default="menunggu_telaah",
            )
        )
        batch_op.add_column(sa.Column("reviewed_by", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("reviewed_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("review_note", sa.Text(), nullable=True))
        batch_op.create_check_constraint(
            "ck_test_results_review_status",
            "review_status IN "
            "('menunggu_telaah', 'tervalidasi_internal', "
            "'perlu_pemeriksaan_ulang', 'tidak_perlu_telaah')",
        )
        batch_op.create_foreign_key(
            "fk_test_results_reviewed_by_users",
            "users",
            ["reviewed_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_test_results_review_created", ["review_status", "created_at"]
        )
    op.execute(
        "UPDATE test_results SET review_status = 'tidak_perlu_telaah' "
        "WHERE sumber_data = 'publikasi'"
    )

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
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["test_result_id"], ["test_results.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_lab_activity_logs_created",
        "lab_activity_logs",
        ["created_at", "id"],
    )
    op.create_index(
        "ix_lab_activity_logs_sample_created",
        "lab_activity_logs",
        ["sample_id", "created_at"],
    )
    op.create_index(
        "ix_lab_activity_logs_event_created",
        "lab_activity_logs",
        ["event_type", "created_at"],
    )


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
