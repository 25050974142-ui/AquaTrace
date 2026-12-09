import sqlite3

from app import create_app, db
from app.config import thresholds
from app.models import DiagnosisThresholdConfig
from scripts.backup_sqlite import backup_sqlite_database


def _sqlite_app(database_path):
    return create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
        }
    )


def test_sqlite_connections_use_production_pragmas(tmp_path):
    app = _sqlite_app(tmp_path / "pragmas.db")
    with app.app_context():
        connection = db.engine.raw_connection()
        try:
            sqlite_connection = connection.driver_connection
            assert sqlite_connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            assert sqlite_connection.execute("PRAGMA synchronous").fetchone()[0] == 1
            assert sqlite_connection.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
            assert sqlite_connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        finally:
            connection.close()


def test_sync_thresholds_cli_appends_a_version_and_is_idempotent(tmp_path):
    app = _sqlite_app(tmp_path / "thresholds.db")
    with app.app_context():
        db.create_all()
        previous = DiagnosisThresholdConfig(
            ph_min=6.8,
            ph_max=8.2,
            kekeruhan_max_ntu=4.2,
            tds_max_mgl=420.0,
            sisa_klorin_min_mgl=0.1,
            sisa_klorin_max_mgl=0.4,
            catatan="Pengaturan sebelumnya.",
        )
        db.session.add(previous)
        db.session.commit()
        previous_id = previous.id

    runner = app.test_cli_runner()
    result = runner.invoke(args=["sync-thresholds"])
    assert result.exit_code == 0, result.output
    assert "dibuat" in result.output

    with app.app_context():
        configs = DiagnosisThresholdConfig.query.order_by(
            DiagnosisThresholdConfig.id
        ).all()
        assert len(configs) == 2
        assert configs[0].id == previous_id
        assert configs[0].ph_min == 6.8
        current = configs[1]
        assert (
            current.ph_min,
            current.ph_max,
            current.kekeruhan_max_ntu,
            current.tds_max_mgl,
            current.sisa_klorin_min_mgl,
            current.sisa_klorin_max_mgl,
        ) == (
            thresholds.PH_MIN,
            thresholds.PH_MAX,
            thresholds.KEKERUHAN_MAX_NTU,
            thresholds.TDS_MAX_MGL,
            thresholds.SISA_KLORIN_MIN_MGL,
            thresholds.SISA_KLORIN_MAX_MGL,
        )

    result = runner.invoke(args=["sync-thresholds"])
    assert result.exit_code == 0, result.output
    assert "sudah sesuai" in result.output
    with app.app_context():
        assert DiagnosisThresholdConfig.query.count() == 2


def test_sqlite_backup_includes_database_data_and_retains_five_latest(tmp_path):
    database_path = tmp_path / "backup-source.db"
    backup_dir = tmp_path / "backups"
    app = _sqlite_app(database_path)
    with app.app_context():
        with db.engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE backup_check (value TEXT)")
            connection.exec_driver_sql(
                "INSERT INTO backup_check (value) VALUES ('preserved')"
            )

    backup_paths = [
        backup_sqlite_database(app, backup_dir=backup_dir) for _ in range(6)
    ]
    assert all(backup_paths)
    retained = list(backup_dir.glob("aquatrace-*.db"))
    assert len(retained) == 5
    with sqlite3.connect(backup_paths[-1]) as backup:
        assert backup.execute("SELECT value FROM backup_check").fetchone()[0] == "preserved"
