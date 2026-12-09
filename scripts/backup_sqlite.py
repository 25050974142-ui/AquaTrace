"""Create a consistent SQLite backup and retain the five newest copies."""

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app, db


def backup_sqlite_database(app, backup_dir=None):
    with app.app_context():
        engine = db.engine
        if engine.dialect.name != "sqlite":
            print("Database bukan SQLite; backup file dilewati.")
            return None

        database_path = engine.url.database
        if not database_path or database_path == ":memory:":
            print("Database SQLite tidak menggunakan file; backup dilewati.")
            return None

        source_path = Path(database_path)
        if not source_path.is_file():
            print("File database SQLite belum ada; backup dilewati.")
            return None

        destination_dir = Path(backup_dir or Path(app.instance_path) / "backups")
        destination_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        destination_path = destination_dir / (
            f"aquatrace-{timestamp}-{uuid4().hex}.db"
        )

        source = engine.raw_connection()
        try:
            destination = sqlite3.connect(destination_path)
            try:
                source.driver_connection.backup(destination)
            finally:
                destination.close()
        except Exception:
            destination_path.unlink(missing_ok=True)
            raise
        finally:
            source.close()

        backups = sorted(
            destination_dir.glob("aquatrace-*.db"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for stale_backup in backups[5:]:
            stale_backup.unlink()

        print(f"Cadangan SQLite dibuat: {destination_path}")
        return destination_path


def main():
    app = create_app()
    backup_sqlite_database(app)


if __name__ == "__main__":
    main()
