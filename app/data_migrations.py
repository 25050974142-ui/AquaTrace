from sqlalchemy import MetaData, inspect, text
from sqlalchemy.schema import CreateTable

from app import db


_ADDITIVE_COLUMNS = {
    "water_sources": (
        ("sumber_data", "VARCHAR(20) NOT NULL DEFAULT 'simulasi'"),
        ("is_simulated", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("referensi", "TEXT"),
    ),
    "river_edges": (
        ("sumber_jarak", "VARCHAR(40) NOT NULL DEFAULT 'simulasi'"),
        ("terverifikasi", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ),
    "test_results": (
        ("sumber_data", "VARCHAR(20) NOT NULL DEFAULT 'simulasi'"),
        ("referensi", "TEXT"),
        ("tanggal_pengambilan", "DATE"),
    ),
}


def _add_missing_columns(connection):
    inspector = inspect(connection)
    for table_name, columns in _ADDITIVE_COLUMNS.items():
        if not inspector.has_table(table_name):
            continue
        existing = {
            column["name"] for column in inspector.get_columns(table_name)
        }
        for column_name, declaration in columns:
            if column_name not in existing:
                table_identifier = connection.dialect.identifier_preparer.quote(
                    table_name
                )
                column_identifier = connection.dialect.identifier_preparer.quote(
                    column_name
                )
                connection.execute(
                    text(
                        f"ALTER TABLE {table_identifier} "
                        f"ADD COLUMN {column_identifier} {declaration}"
                    )
                )
                existing.add(column_name)


def _rebuild_sqlite_table(connection, model, table_name):
    old_columns = {
        column["name"] for column in inspect(connection).get_columns(table_name)
    }
    temporary_name = f"{table_name}_phase_d_new"
    metadata = MetaData()
    metadata.reflect(bind=connection)
    new_table = model.__table__.to_metadata(metadata, name=temporary_name)
    create_statement = CreateTable(new_table).compile(dialect=connection.dialect)
    connection.exec_driver_sql(str(create_statement))

    copy_columns = [
        column.name for column in model.__table__.columns if column.name in old_columns
    ]
    quoted = ", ".join(f'"{column}"' for column in copy_columns)
    connection.execute(
        text(
            f'INSERT INTO "{temporary_name}" ({quoted}) '
            f'SELECT {quoted} FROM "{table_name}"'
        )
    )
    connection.execute(text(f'DROP TABLE "{table_name}"'))
    connection.execute(
        text(f'ALTER TABLE "{temporary_name}" RENAME TO "{table_name}"')
    )
    for index in model.__table__.indexes:
        index.create(bind=connection, checkfirst=True)


def _migrate_sqlite_tables(connection):
    from app.models import Region, TestResult, WaterSource

    inspector = inspect(connection)
    if inspector.has_table("regions"):
        checks = inspector.get_check_constraints("regions")
        level_check = next(
            (check["sqltext"] for check in checks if check.get("name") == "ck_regions_level"),
            "",
        )
        if "kabupaten" not in level_check:
            _rebuild_sqlite_table(connection, Region, "regions")

    inspector = inspect(connection)
    if inspector.has_table("water_sources"):
        columns = {
            column["name"]: column for column in inspector.get_columns("water_sources")
        }
        if any(columns[name]["nullable"] is False for name in ("region_id", "lat", "lng")):
            _rebuild_sqlite_table(connection, WaterSource, "water_sources")

    inspector = inspect(connection)
    if inspector.has_table("test_results"):
        columns = {
            column["name"]: column for column in inspector.get_columns("test_results")
        }
        checks = inspector.get_check_constraints("test_results")
        verdict_check = next(
            (check["sqltext"] for check in checks if check.get("name") == "ck_results_vonis"),
            "",
        )
        if (
            columns["sample_id"]["nullable"] is False
            or columns["vonis"]["nullable"] is False
            or columns["kekeruhan_ntu"]["nullable"] is False
            or "IS NULL" not in verdict_check.upper()
            or not any(
                check.get("name") == "ck_results_turbidity"
                and "IS NULL" in check.get("sqltext", "").upper()
                for check in checks
            )
        ):
            from app.models import DiagnosisThresholdConfig

            DiagnosisThresholdConfig.__table__.create(bind=connection, checkfirst=True)
            _rebuild_sqlite_table(connection, TestResult, "test_results")


def _migrate_mysql_tables(connection):
    inspector = inspect(connection)
    if inspector.has_table("regions"):
        checks = inspector.get_check_constraints("regions")
        if not any(
            "kabupaten" in check.get("sqltext", "").lower()
            for check in checks
            if check.get("name") == "ck_regions_level"
        ):
            connection.execute(text("ALTER TABLE regions DROP CHECK ck_regions_level"))
            connection.execute(
                text(
                    "ALTER TABLE regions ADD CONSTRAINT ck_regions_level "
                    "CHECK (level IN "
                    "('provinsi', 'kabupaten', 'kota', 'kecamatan', 'desa'))"
                )
            )

    if inspector.has_table("water_sources"):
        connection.execute(
            text(
                "ALTER TABLE water_sources "
                "MODIFY region_id INTEGER NULL, "
                "MODIFY lat FLOAT NULL, MODIFY lng FLOAT NULL"
            )
        )

    if inspector.has_table("test_results"):
        checks = inspect(connection).get_check_constraints("test_results")
        if any(
            check.get("name") == "ck_results_vonis"
            and "IS NULL" not in check.get("sqltext", "").upper()
            for check in checks
        ):
            connection.execute(
                text("ALTER TABLE test_results DROP CHECK ck_results_vonis")
            )
            connection.execute(
                text(
                    "ALTER TABLE test_results ADD CONSTRAINT ck_results_vonis "
                    "CHECK (vonis IS NULL OR vonis IN "
                    "('BERSIH', 'WASPADA', 'TIDAK_LAYAK'))"
                )
            )
        connection.execute(
            text(
                "ALTER TABLE test_results "
                "MODIFY sample_id INTEGER NULL, MODIFY vonis VARCHAR(20) NULL, "
                "MODIFY kekeruhan_ntu FLOAT NULL"
            )
        )
        checks = inspect(connection).get_check_constraints("test_results")
        turbidity_check = next(
            (
                check.get("sqltext", "")
                for check in checks
                if check.get("name") == "ck_results_turbidity"
            ),
            "",
        )
        if "IS NULL" not in turbidity_check.upper():
            if turbidity_check:
                connection.execute(
                    text("ALTER TABLE test_results DROP CHECK ck_results_turbidity")
                )
            connection.execute(
                text(
                    "ALTER TABLE test_results ADD CONSTRAINT ck_results_turbidity "
                    "CHECK (kekeruhan_ntu IS NULL OR "
                    "(kekeruhan_ntu >= 0 AND kekeruhan_ntu <= 1000))"
                )
            )


def _migrate_postgresql_tables(connection):
    inspector = inspect(connection)
    if inspector.has_table("regions"):
        checks = inspector.get_check_constraints("regions")
        level_check = next(
            (check["sqltext"] for check in checks if check.get("name") == "ck_regions_level"),
            "",
        )
        if "kabupaten" not in level_check:
            connection.execute(text("ALTER TABLE regions DROP CONSTRAINT ck_regions_level"))
            connection.execute(
                text(
                    "ALTER TABLE regions ADD CONSTRAINT ck_regions_level "
                    "CHECK (level IN "
                    "('provinsi', 'kabupaten', 'kota', 'kecamatan', 'desa'))"
                )
            )

    if inspector.has_table("water_sources"):
        columns = {
            column["name"]: column for column in inspector.get_columns("water_sources")
        }
        for column_name in ("region_id", "lat", "lng"):
            if not columns[column_name]["nullable"]:
                connection.execute(
                    text(
                        f"ALTER TABLE water_sources "
                        f"ALTER COLUMN {column_name} DROP NOT NULL"
                    )
                )

    if inspector.has_table("test_results"):
        columns = {
            column["name"]: column for column in inspector.get_columns("test_results")
        }
        checks = inspect(connection).get_check_constraints("test_results")
        verdict_check = next(
            (check["sqltext"] for check in checks if check.get("name") == "ck_results_vonis"),
            "",
        )
        if columns["sample_id"]["nullable"] is False:
            connection.execute(
                text("ALTER TABLE test_results ALTER COLUMN sample_id DROP NOT NULL")
            )
        if columns["vonis"]["nullable"] is False:
            connection.execute(
                text("ALTER TABLE test_results ALTER COLUMN vonis DROP NOT NULL")
            )
        if columns["kekeruhan_ntu"]["nullable"] is False:
            connection.execute(
                text(
                    "ALTER TABLE test_results "
                    "ALTER COLUMN kekeruhan_ntu DROP NOT NULL"
                )
            )
        if "IS NULL" not in verdict_check.upper():
            connection.execute(
                text("ALTER TABLE test_results DROP CONSTRAINT ck_results_vonis")
            )
            connection.execute(
                text(
                    "ALTER TABLE test_results ADD CONSTRAINT ck_results_vonis "
                    "CHECK (vonis IS NULL OR vonis IN "
                    "('BERSIH', 'WASPADA', 'TIDAK_LAYAK'))"
                )
            )
        turbidity_check = next(
            (
                check["sqltext"]
                for check in checks
                if check.get("name") == "ck_results_turbidity"
            ),
            "",
        )
        if "IS NULL" not in turbidity_check.upper():
            if turbidity_check:
                connection.execute(
                    text(
                        "ALTER TABLE test_results "
                        "DROP CONSTRAINT ck_results_turbidity"
                    )
                )
            connection.execute(
                text(
                    "ALTER TABLE test_results ADD CONSTRAINT ck_results_turbidity "
                    "CHECK (kekeruhan_ntu IS NULL OR "
                    "(kekeruhan_ntu >= 0 AND kekeruhan_ntu <= 1000))"
                )
            )


def ensure_phase_d_schema():
    """Apply additive provenance columns and safe nullability/check migrations."""
    dialect = db.session.get_bind().dialect.name

    if dialect == "sqlite":
        with db.engine.connect() as connection:
            try:
                connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
                connection.commit()
                with connection.begin():
                    _add_missing_columns(connection)
                    _migrate_sqlite_tables(connection)
                    violations = connection.exec_driver_sql(
                        "PRAGMA foreign_key_check"
                    ).fetchall()
                    if violations:
                        raise RuntimeError(
                            "Migrasi Fase D menghasilkan pelanggaran foreign key: "
                            f"{violations}"
                        )
            finally:
                if connection.in_transaction():
                    connection.rollback()
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()
    elif dialect == "mysql":
        with db.engine.begin() as connection:
            _add_missing_columns(connection)
            _migrate_mysql_tables(connection)
    elif dialect == "postgresql":
        with db.engine.begin() as connection:
            _add_missing_columns(connection)
            _migrate_postgresql_tables(connection)
    else:
        raise RuntimeError(f"Migrasi Fase D tidak mendukung database {dialect}.")


def ensure_admin_schema():
    """Create the additive diagnosis-configuration history table if needed."""
    from app.models import DiagnosisThresholdConfig

    with db.engine.begin() as connection:
        DiagnosisThresholdConfig.__table__.create(bind=connection, checkfirst=True)
