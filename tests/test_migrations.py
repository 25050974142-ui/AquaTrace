import os
import sqlite3
import subprocess
import sys
from pathlib import Path


def test_flask_db_upgrade_builds_clean_database_schema(tmp_path):
    database_path = tmp_path / "alembic-clean.db"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

    subprocess.run(
        [
            sys.executable,
            "-m",
            "flask",
            "--app",
            "run.py",
            "db",
            "upgrade",
        ],
        cwd=repository_root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        timeout=90,
    )

    with sqlite3.connect(database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert {
            "alembic_version",
            "users",
            "water_sources",
            "iot_devices",
            "sensor_readings",
            "iot_audit_logs",
            "notification_logs",
            "water_quality_parameters",
            "lab_activity_logs",
            "system_audit_logs",
        } <= tables
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(water_sources)")
        }
        assert "foto_path" in columns
        assert "status_verifikasi" in columns
        result_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(test_results)")
        }
        sample_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(samples)")
        }
        threshold_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(diagnosis_threshold_configs)"
            )
        }
        assert "sisa_klorin_mgl" in result_columns
        assert {
            "review_status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
            "threshold_config_id",
        } <= result_columns
        assert "submission_key" in sample_columns
        result_info = {
            row[1]: row
            for row in connection.execute("PRAGMA table_info(test_results)")
        }
        assert result_info["kekeruhan_ntu"][3] == 0
        result_table = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'test_results'"
        ).fetchone()[0]
        assert "kekeruhan_ntu IS NULL" in result_table
        assert {
            "sisa_klorin_min_mgl",
            "sisa_klorin_max_mgl",
        } <= threshold_columns
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()[0]


def test_source_verification_migration_defaults_existing_rows_and_downgrades(
    tmp_path,
):
    database_path = tmp_path / "alembic-verification.db"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

    def run_migration(*arguments):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "flask",
                "--app",
                "run.py",
                "db",
                *arguments,
            ],
            cwd=repository_root,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )

    run_migration("upgrade", "c8d54ea7132b")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO water_sources (
                nama, tipe, status_terakhir, status_sensor, sumber_data,
                is_simulated, created_at
            ) VALUES (
                'Sumber lama', 'sungai', 'belum_diuji', 'belum_ada',
                'laporan', 0, '2026-01-01 00:00:00'
            )
            """
        )

    run_migration("upgrade")
    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "SELECT status_verifikasi FROM water_sources WHERE nama = 'Sumber lama'"
        ).fetchone()
        assert row == ("terverifikasi",)
        try:
            connection.execute(
                """
                INSERT INTO water_sources (
                    nama, tipe, status_verifikasi, status_terakhir, status_sensor,
                    sumber_data, is_simulated, created_at
                ) VALUES (
                    'Status invalid', 'sungai', 'invalid', 'belum_diuji',
                    'belum_ada', 'laporan', 0, '2026-01-01 00:00:00'
                )
                """
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("Status verifikasi di luar CHECK constraint diterima.")

    run_migration("downgrade", "c8d54ea7132b")
    with sqlite3.connect(database_path) as connection:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(water_sources)")
        }
        assert "status_verifikasi" not in columns


def test_optional_turbidity_migration_upgrades_and_downgrades(tmp_path):
    database_path = tmp_path / "alembic-optional-turbidity.db"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

    def run_migration(*arguments):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "flask",
                "--app",
                "run.py",
                "db",
                *arguments,
            ],
            cwd=repository_root,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )

    run_migration("upgrade", "b7e5d6c3a901")
    run_migration("upgrade")
    with sqlite3.connect(database_path) as connection:
        column = next(
            row
            for row in connection.execute("PRAGMA table_info(test_results)")
            if row[1] == "kekeruhan_ntu"
        )
        table_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'test_results'"
        ).fetchone()[0]
        assert column[3] == 0
        assert "kekeruhan_ntu IS NULL" in table_sql

    run_migration("downgrade", "b7e5d6c3a901")
    with sqlite3.connect(database_path) as connection:
        column = next(
            row
            for row in connection.execute("PRAGMA table_info(test_results)")
            if row[1] == "kekeruhan_ntu"
        )
        assert column[3] == 1


def test_optional_turbidity_migration_refuses_data_loss_on_downgrade(tmp_path):
    database_path = tmp_path / "alembic-optional-turbidity-null.db"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

    def run_migration(*arguments, check=True):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "flask",
                "--app",
                "run.py",
                "db",
                *arguments,
            ],
            cwd=repository_root,
            env=environment,
            check=check,
            capture_output=True,
            text=True,
            timeout=90,
        )

    run_migration("upgrade", "b7e5d6c3a901")
    run_migration("upgrade")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO water_sources (
                nama, tipe, status_terakhir, status_sensor, sumber_data,
                is_simulated, status_verifikasi, created_at
            ) VALUES (
                'Sumber publikasi', 'sungai', 'belum_diuji', 'belum_ada',
                'publikasi', 0, 'terverifikasi', '2026-01-01 00:00:00'
            )
            """
        )
        connection.execute(
            """
            INSERT INTO test_results (
                source_id, ph, kekeruhan_ntu, tds_mgl, vonis, jejak_keputusan,
                sumber_data, referensi, tanggal_pengambilan, created_at
            ) VALUES (
                1, 7.2, NULL, 294, NULL, 'Hasil publikasi tanpa klasifikasi',
                'publikasi', 'referensi', '2023-03-12', '2026-01-01 00:00:00'
            )
            """
        )
        connection.commit()

    downgrade = run_migration(
        "downgrade", "b7e5d6c3a901", check=False
    )
    assert downgrade.returncode != 0
    assert "Downgrade dibatalkan" in downgrade.stdout + downgrade.stderr
    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM test_results WHERE kekeruhan_ntu IS NULL"
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()[0] == "4f2c8a9b1d73"


def test_lab_review_migration_preserves_results_and_marks_publications(tmp_path):
    database_path = tmp_path / "alembic-lab-review.db"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

    def run_migration(*arguments):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "flask",
                "--app",
                "run.py",
                "db",
                *arguments,
            ],
            cwd=repository_root,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )

    run_migration("upgrade", "4f2c8a9b1d73")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO water_sources (
                nama, tipe, status_terakhir, status_sensor, sumber_data,
                is_simulated, status_verifikasi, created_at
            ) VALUES (
                'Sumber review', 'sungai', 'belum_diuji', 'belum_ada',
                'publikasi', 0, 'terverifikasi', '2026-01-01 00:00:00'
            )
            """
        )
        connection.execute(
            """
            INSERT INTO test_results (
                source_id, ph, tds_mgl, vonis, jejak_keputusan,
                sumber_data, created_at
            ) VALUES (
                1, 7.0, 100, NULL, 'Data publikasi',
                'publikasi', '2026-01-01 00:00:00'
            )
            """
        )
        connection.execute(
            """
            INSERT INTO test_results (
                source_id, ph, tds_mgl, vonis, jejak_keputusan,
                sumber_data, created_at
            ) VALUES (
                1, 7.0, 100, 'BERSIH', 'Hasil lab',
                'lab', '2026-01-02 00:00:00'
            )
            """
        )
        connection.commit()

    run_migration("upgrade")
    with sqlite3.connect(database_path) as connection:
        statuses = connection.execute(
            "SELECT sumber_data, review_status FROM test_results ORDER BY id"
        ).fetchall()
        assert statuses == [
            ("publikasi", "tidak_perlu_telaah"),
            ("lab", "menunggu_telaah"),
        ]
        assert connection.execute(
            "SELECT COUNT(*) FROM lab_activity_logs"
        ).fetchone()[0] == 0

    run_migration("downgrade", "4f2c8a9b1d73")
    with sqlite3.connect(database_path) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(test_results)")
        }
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert "review_status" not in columns
        assert "lab_activity_logs" not in tables
        assert connection.execute("SELECT COUNT(*) FROM test_results").fetchone()[0] == 2


def test_post_c9_migrations_complete_partially_existing_sqlite_schema(tmp_path):
    database_path = tmp_path / "alembic-partial-post-c9.db"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

    def run_migration(*arguments):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "flask",
                "--app",
                "run.py",
                "db",
                *arguments,
            ],
            cwd=repository_root,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )

    run_migration("upgrade", "4f2c8a9b1d73")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "ALTER TABLE test_results ADD COLUMN "
            "review_status VARCHAR(32) NOT NULL DEFAULT 'menunggu_telaah'"
        )
        connection.execute(
            """
            CREATE TABLE lab_activity_logs (
                id INTEGER PRIMARY KEY,
                event_type VARCHAR(40) NOT NULL,
                actor_id INTEGER,
                sample_id INTEGER,
                test_result_id INTEGER,
                summary TEXT NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )

    run_migration("upgrade", "c9f4b73e5a10")
    with sqlite3.connect(database_path) as connection:
        result_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(test_results)")
        }
        assert {
            "review_status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        } <= result_columns
        activity_indexes = {
            row[1] for row in connection.execute("PRAGMA index_list(lab_activity_logs)")
        }
        assert {
            "ix_lab_activity_logs_created",
            "ix_lab_activity_logs_sample_created",
            "ix_lab_activity_logs_event_created",
        } <= activity_indexes
        connection.execute(
            """
            CREATE TABLE system_audit_logs (
                id INTEGER PRIMARY KEY,
                actor_id INTEGER,
                action VARCHAR(40) NOT NULL,
                entity_type VARCHAR(40) NOT NULL,
                entity_id VARCHAR(80),
                summary TEXT NOT NULL,
                before_json TEXT,
                after_json TEXT,
                created_at DATETIME NOT NULL
            )
            """
        )

    run_migration("upgrade", "aa72cb5163b1")
    with sqlite3.connect(database_path) as connection:
        audit_indexes = {
            row[1] for row in connection.execute("PRAGMA index_list(system_audit_logs)")
        }
        assert {
            "ix_system_audit_logs_created",
            "ix_system_audit_logs_actor_created",
            "ix_system_audit_logs_entity",
        } <= audit_indexes
        connection.execute(
            "ALTER TABLE samples ADD COLUMN submission_key VARCHAR(36)"
        )
        connection.execute(
            "ALTER TABLE test_results ADD COLUMN threshold_config_id INTEGER"
        )

    run_migration("upgrade")
    with sqlite3.connect(database_path) as connection:
        sample_unique_columns = [
            tuple(
                row[2]
                for row in connection.execute(
                    f"PRAGMA index_info('{index[1]}')"
                )
            )
            for index in connection.execute("PRAGMA index_list(samples)")
            if index[2]
        ]
        result_indexes = {
            row[1] for row in connection.execute("PRAGMA index_list(test_results)")
        }
        result_foreign_keys = {
            row[2] for row in connection.execute("PRAGMA foreign_key_list(test_results)")
        }
        assert ("submission_key",) in sample_unique_columns
        assert "ix_test_results_threshold_config" in result_indexes
        assert "diagnosis_threshold_configs" in result_foreign_keys
