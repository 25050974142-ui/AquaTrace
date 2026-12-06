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
        threshold_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(diagnosis_threshold_configs)"
            )
        }
        assert "sisa_klorin_mgl" in result_columns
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
