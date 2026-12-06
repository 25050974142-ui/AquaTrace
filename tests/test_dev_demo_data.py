import pytest

from app import create_app, db
from app.models import RiverEdge, Sample, TestResult, User, WaterSource
from tests.dev_demo_data import seed_demo_data


def _demo_app(database_path):
    return create_app(
        {
            "APP_ENV": "development",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
        }
    )


def test_demo_seed_uses_a_separate_sqlite_database_and_only_simulated_rows(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "demo.sqlite"
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("FLASK_ENV", raising=False)
    monkeypatch.setenv("DATABASE_URL", "")

    seed_demo_data(database_path)
    seed_demo_data(database_path)

    app = _demo_app(database_path)
    with app.app_context():
        sources = WaterSource.query.all()
        results = TestResult.query.all()
        edges = RiverEdge.query.all()
        samples = Sample.query.all()
        assert len(sources) == 3
        assert all(
            source.sumber_data == "simulasi"
            and source.is_simulated
            and source.referensi.startswith("DEMO/SIMULASI")
            and source.lat is None
            and source.lng is None
            for source in sources
        )
        assert all(result.sumber_data == "simulasi" for result in results)
        assert all(
            edge.sumber_jarak == "simulasi" and not edge.terverifikasi
            for edge in edges
        )
        assert all(sample.diajukan_oleh is None for sample in samples)
        assert User.query.count() == 0
        assert (len(samples), len(results), len(edges)) == (3, 2, 2)


def test_demo_seed_refuses_production_without_creating_database(tmp_path, monkeypatch):
    database_path = tmp_path / "blocked-demo.sqlite"
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "")

    with pytest.raises(SystemExit, match="ditolak saat APP_ENV"):
        seed_demo_data(database_path)

    assert not database_path.exists()


def test_demo_seed_refuses_configured_production_or_shared_database(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "shared-demo.sqlite"
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")

    with pytest.raises(SystemExit, match="tidak boleh sama"):
        seed_demo_data(database_path)

    assert not database_path.exists()

    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/aquatrace")
    with pytest.raises(SystemExit, match="bukan SQLite"):
        seed_demo_data(tmp_path / "blocked-postgres.sqlite")
