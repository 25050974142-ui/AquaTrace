import re

import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import RiverEdge, Sample, TestResult, User, WaterSource


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "route-smoke-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'route-smoke.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        db.session.add_all(
            [
                User(
                    nama=role,
                    email=f"{role}@route-smoke.test",
                    password_hash=generate_password_hash("test-only-password"),
                    role=role,
                    aktif=True,
                )
                for role in ("warga", "petugas_lab", "admin")
            ]
        )
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _login(client, email):
    page = client.get("/login").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "test-only-password",
        },
    )


def _get_route_paths(application):
    paths = set()
    for rule in application.url_map.iter_rules():
        if "GET" not in rule.methods or rule.endpoint == "static":
            continue
        paths.add(re.sub(r"<[^<>]+>", "1", rule.rule))
    return sorted(paths)


def _assert_routes_open_without_server_errors(clients, paths):
    for label, client in clients:
        for path in paths:
            response = client.get(path, buffered=False)
            status_code = response.status_code
            response.close()
            assert status_code < 500, (
                f"{label} GET {path} returned HTTP {status_code}"
            )


def _add_sparse_test_data(application):
    with application.app_context():
        warga = User.query.filter_by(role="warga").one()
        source = WaterSource(
            nama="Sumber Uji A",
            tipe="sungai",
            status_terakhir="belum_diuji",
            status_sensor="belum_ada",
            status_verifikasi="terverifikasi",
            sumber_data="laporan",
            is_simulated=True,
            dibuat_oleh=warga.id,
        )
        clean_source = WaterSource(
            nama="Sumber Uji B",
            tipe="mata_air",
            status_terakhir="BERSIH",
            status_sensor="belum_ada",
            status_verifikasi="terverifikasi",
            sumber_data="laporan",
            is_simulated=True,
            dibuat_oleh=warga.id,
        )
        db.session.add_all([source, clean_source])
        db.session.flush()
        waiting_sample = Sample(
            source_id=source.id,
            diajukan_oleh=warga.id,
            asal="warga",
            prioritas=False,
            status="menunggu",
        )
        completed_sample = Sample(
            source_id=clean_source.id,
            diajukan_oleh=warga.id,
            asal="warga",
            prioritas=False,
            status="selesai",
        )
        db.session.add_all([waiting_sample, completed_sample])
        db.session.flush()
        db.session.add(
            TestResult(
                sample_id=completed_sample.id,
                source_id=clean_source.id,
                ph=7.1,
                kekeruhan_ntu=1.0,
                tds_mgl=100,
                vonis="BERSIH",
                jejak_keputusan="Fixture hasil uji untuk smoke test.",
                sumber_data="lab",
                diuji_oleh=User.query.filter_by(role="petugas_lab").one().id,
            )
        )
        db.session.commit()


def test_get_routes_render_for_all_roles_with_empty_and_sparse_data(app):
    anonymous = app.test_client()
    clients = [("anonymous", anonymous)]
    for role in ("warga", "petugas_lab", "admin"):
        client = app.test_client()
        response = _login(client, f"{role}@route-smoke.test")
        assert response.status_code == 302
        clients.append((role, client))

    paths = _get_route_paths(app)
    _assert_routes_open_without_server_errors(clients, paths)

    admin = dict(clients)["admin"]
    staff = dict(clients)["petugas_lab"]
    warga = dict(clients)["warga"]
    assert "Belum ada sumber terverifikasi" in admin.get(
        "/admin/jaringan"
    ).get_data(as_text=True)
    assert "Belum ada sumber terverifikasi" in staff.get(
        "/petugas/lacak-dampak"
    ).get_data(as_text=True)
    assert "Belum ada sumber terverifikasi" in warga.get(
        "/warga/terdekat"
    ).get_data(as_text=True)

    _add_sparse_test_data(app)
    _assert_routes_open_without_server_errors(clients, paths)

    admin_filter = admin.get("/admin/sumber-air?q=tidak-ada-hasil")
    assert admin_filter.status_code == 200
    assert "Tidak ada sumber yang cocok" in admin_filter.get_data(as_text=True)
    assert "Reset filter" in admin_filter.get_data(as_text=True)
    public_filter = anonymous.get("/publik?q=tidak-ada-hasil")
    assert public_filter.status_code == 200
    assert "Ubah atau reset kriteria pencarian" in public_filter.get_data(
        as_text=True
    )
    warga_filter = warga.get("/warga/cari-sumber?q=tidak-ada-hasil")
    assert warga_filter.status_code == 200
    assert "Ubah atau reset beberapa kriteria pencarian" in warga_filter.get_data(
        as_text=True
    )
