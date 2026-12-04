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
