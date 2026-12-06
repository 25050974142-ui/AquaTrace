"""Create a local-only, clearly simulated demo database."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEMO_DATABASE_PATH = REPOSITORY_ROOT / "instance" / "aquatrace-demo.sqlite"
DEMO_REFERENCE = "DEMO/SIMULASI; bukan data lapangan atau hasil resmi."
DEMO_SOURCE_NAMES = (
    "DEMO-SIMULASI-Hulu",
    "DEMO-SIMULASI-Hilir",
    "DEMO-SIMULASI-Mata-Air",
)


def _ensure_safe_database(database_path):
    load_dotenv()
    app_env = (
        os.environ.get("APP_ENV")
        or os.environ.get("FLASK_ENV")
        or "development"
    ).strip().casefold()
    if app_env in {"prod", "production"}:
        raise SystemExit("Data demo ditolak saat APP_ENV adalah production.")

    configured_url = os.environ.get("DATABASE_URL", "").strip()
    if not configured_url:
        return
    configured_database = make_url(configured_url)
    if configured_database.get_backend_name() != "sqlite":
        raise SystemExit(
            "Data demo hanya memakai SQLite lokal; DATABASE_URL saat ini "
            "bukan SQLite."
        )
    if not configured_database.database or configured_database.database == ":memory:":
        raise SystemExit(
            "DATABASE_URL harus menunjuk file SQLite berbeda dari database demo."
        )

    configured_path = Path(configured_database.database)
    if not configured_path.is_absolute():
        configured_path = REPOSITORY_ROOT / configured_path
    if configured_path.resolve() == database_path.resolve():
        raise SystemExit(
            "Database demo tidak boleh sama dengan DATABASE_URL aplikasi."
        )


def _existing_demo_database_is_complete(
    WaterSource, RiverEdge, Sample, TestResult
):
    sources = WaterSource.query.order_by(WaterSource.nama).all()
    if not sources:
        if any(
            model.query.count()
            for model in (RiverEdge, Sample, TestResult)
        ):
            raise RuntimeError(
                "Database demo memiliki data tanpa sumber; tidak ada perubahan."
            )
        return False

    if (
        {source.nama for source in sources} != set(DEMO_SOURCE_NAMES)
        or any(
            not source.is_simulated or source.sumber_data != "simulasi"
            for source in sources
        )
        or any(result.sumber_data != "simulasi" for result in TestResult.query.all())
        or any(
            edge.sumber_jarak != "simulasi" or edge.terverifikasi
            for edge in RiverEdge.query.all()
        )
        or Sample.query.count() != 3
        or TestResult.query.count() != 2
        or RiverEdge.query.count() != 2
    ):
        raise RuntimeError(
            "Database demo sudah berisi data lain atau tidak lengkap; "
            "tidak ada perubahan."
        )
    return True


def seed_demo_data(database_path=DEMO_DATABASE_PATH):
    """Create stable simulated rows in a SQLite file separate from the app DB."""
    database_path = Path(database_path).resolve()
    _ensure_safe_database(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    from app import create_app, db
    from app.models import RiverEdge, Sample, TestResult, WaterSource

    application = create_app(
        {
            "APP_ENV": "development",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
        }
    )
    with application.app_context():
        db.create_all()
        if _existing_demo_database_is_complete(
            WaterSource, RiverEdge, Sample, TestResult
        ):
            print(f"Data demo simulasi sudah tersedia: {database_path}")
            return

        hulu = WaterSource(
            nama=DEMO_SOURCE_NAMES[0],
            tipe="sungai",
            status_terakhir="WASPADA",
            status_sensor="belum_ada",
            status_verifikasi="terverifikasi",
            sumber_data="simulasi",
            is_simulated=True,
            referensi=DEMO_REFERENCE,
        )
        hilir = WaterSource(
            nama=DEMO_SOURCE_NAMES[1],
            tipe="sungai",
            status_terakhir="BERSIH",
            status_sensor="belum_ada",
            status_verifikasi="terverifikasi",
            sumber_data="simulasi",
            is_simulated=True,
            referensi=DEMO_REFERENCE,
        )
        mata_air = WaterSource(
            nama=DEMO_SOURCE_NAMES[2],
            tipe="mata_air",
            status_terakhir="belum_diuji",
            status_sensor="belum_ada",
            status_verifikasi="terverifikasi",
            sumber_data="simulasi",
            is_simulated=True,
            referensi=DEMO_REFERENCE,
        )
        db.session.add_all([hulu, hilir, mata_air])
        db.session.flush()

        completed_hulu = Sample(
            source_id=hulu.id,
            asal="warga",
            prioritas=False,
            status="selesai",
        )
        completed_hilir = Sample(
            source_id=hilir.id,
            asal="warga",
            prioritas=False,
            status="selesai",
        )
        waiting_spring = Sample(
            source_id=mata_air.id,
            asal="warga",
            prioritas=False,
            status="menunggu",
        )
        db.session.add_all([completed_hulu, completed_hilir, waiting_spring])
        db.session.flush()
        db.session.add_all(
            [
                TestResult(
                    sample_id=completed_hulu.id,
                    source_id=hulu.id,
                    ph=7.1,
                    kekeruhan_ntu=8.0,
                    tds_mgl=200,
                    vonis="WASPADA",
                    jejak_keputusan=DEMO_REFERENCE,
                    sumber_data="simulasi",
                    referensi=DEMO_REFERENCE,
                ),
                TestResult(
                    sample_id=completed_hilir.id,
                    source_id=hilir.id,
                    ph=7.2,
                    kekeruhan_ntu=1.2,
                    tds_mgl=120,
                    vonis="BERSIH",
                    jejak_keputusan=DEMO_REFERENCE,
                    sumber_data="simulasi",
                    referensi=DEMO_REFERENCE,
                ),
            ]
        )
        db.session.add_all(
            [
                RiverEdge(
                    dari_source_id=hulu.id,
                    ke_source_id=hilir.id,
                    jarak_km=2.0,
                    sumber_jarak="simulasi",
                    terverifikasi=False,
                ),
                RiverEdge(
                    dari_source_id=hilir.id,
                    ke_source_id=mata_air.id,
                    jarak_km=1.4,
                    sumber_jarak="simulasi",
                    terverifikasi=False,
                ),
            ]
        )
        db.session.commit()
        print(f"Database demo lokal berisi data SIMULASI: {database_path}")


def main():
    seed_demo_data()


if __name__ == "__main__":
    main()
