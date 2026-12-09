import re

import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import (
    LabActivityLog,
    Region,
    RiverEdge,
    Sample,
    TestResult,
    User,
    WaterSource,
)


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
    assert "Belum ada titik pantau terverifikasi" in admin.get(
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


def test_end_to_end_citizen_report_lab_history_and_dashboards(app):
    with app.app_context():
        region = Region(nama="Wilayah Alur E2E", level="kecamatan")
        db.session.add(region)
        db.session.commit()
        region_id = region.id

    citizen = app.test_client()
    assert _login(citizen, "warga@route-smoke.test").status_code == 302
    report_form = citizen.get("/warga/sumber/baru").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', report_form).group(1)
    response = citizen.post(
        "/warga/sumber/baru",
        data={
            "csrf_token": token,
            "nama": "Sumber Alur Uji End-to-end",
            "tipe": "sumur",
            "region_id": str(region_id),
            "lat": "-7.25",
            "lng": "112.75",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        source = WaterSource.query.filter_by(
            nama="Sumber Alur Uji End-to-end"
        ).one()
        sample = Sample.query.filter_by(source_id=source.id).one()
        source_id = source.id
        sample_id = sample.id
        assert sample.status == "menunggu"
        assert source.status_verifikasi == "menunggu"

    lab = app.test_client()
    assert _login(lab, "petugas_lab@route-smoke.test").status_code == 302
    queue = lab.get("/petugas/antrean").get_data(as_text=True)
    queue_data = lab.get("/api/queue").json["data"]
    assert any(
        item["source_name"] == "Sumber Alur Uji End-to-end"
        for lane in ("priority", "regular")
        for item in queue_data[lane]
    )
    queue_token = re.search(r'name="csrf_token" value="([^"]+)"', queue).group(1)
    claimed = lab.post(
        "/petugas/antrean/proses-next",
        data={"csrf_token": queue_token},
    )
    assert claimed.status_code == 302
    assert claimed.location.endswith(f"/petugas/diagnosis/{sample_id}")

    for field, value in (
        ("ph", "7"),
        ("kekeruhan_ntu", "1"),
        ("tds_mgl", "100"),
        ("sisa_klorin_mgl", "0.3"),
    ):
        page = lab.get(f"/petugas/diagnosis/{sample_id}").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        response = lab.post(
            f"/petugas/diagnosis/{sample_id}",
            data={"csrf_token": token, "field": field, "value": value},
        )
        assert response.status_code == 302

    review = lab.get(f"/petugas/diagnosis/{sample_id}").get_data(as_text=True)
    assert "Hasil screening: BERSIH" in review
    token = re.search(r'name="csrf_token" value="([^"]+)"', review).group(1)
    saved = lab.post(
        f"/petugas/diagnosis/{sample_id}",
        data={"csrf_token": token, "action": "save"},
    )
    assert saved.status_code == 302
    with app.app_context():
        result = TestResult.query.filter_by(sample_id=sample_id).one()
        result_id = result.id
        assert result.review_status == "menunggu_telaah"
        assert db.session.get(Sample, sample_id).status == "selesai"

    history_visual = lab.get(f"/api/linked-list/{source_id}").json["data"]
    assert history_visual["head"] == result_id
    assert history_visual["tail"] == result_id
    assert history_visual["entries"][0]["id"] == result_id
    decision_visual = lab.get(
        "/api/tree/decision?ph=7&kekeruhan_ntu=1&tds_mgl=100&sisa_klorin_mgl=0.3"
    ).json["data"]
    assert decision_visual["evaluation"]["verdict"] == result.vonis

    reviewer = app.test_client()
    assert _login(reviewer, "admin@route-smoke.test").status_code == 302
    result_page = reviewer.get(f"/petugas/hasil?q={result_id}")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"',
        result_page.get_data(as_text=True),
    ).group(1)
    validated = reviewer.post(
        f"/petugas/hasil/{result_id}/telaah?q={result_id}",
        data={"csrf_token": token, "review_status": "tervalidasi_internal"},
    )
    assert validated.status_code == 302
    with app.app_context():
        result = db.session.get(TestResult, result_id)
        assert result.review_status == "tervalidasi_internal"
        assert result.reviewer.role == "admin"
        assert LabActivityLog.query.filter_by(
            event_type="hasil_diteliti", test_result_id=result_id
        ).count() == 1

    staff_history = lab.get(f"/petugas/sumber/{source_id}/riwayat").get_data(
        as_text=True
    )
    assert "Sumber Alur Uji End-to-end" in staff_history
    assert "BERSIH" in staff_history
    assert "Ditelaah internal" in staff_history

    citizen_dashboard = citizen.get("/warga/dashboard").get_data(as_text=True)
    assert 'data-stat="my-completed" data-value="1"' in citizen_dashboard
    citizen_detail = citizen.get(f"/warga/sampel/{sample_id}").get_data(as_text=True)
    assert "Indikasi screening: BERSIH" in citizen_detail
    citizen_history = citizen.get(
        f"/warga/sumber/{source_id}/riwayat"
    ).get_data(as_text=True)
    assert "Sumber Alur Uji End-to-end" in citizen_history

    admin = app.test_client()
    assert _login(admin, "admin@route-smoke.test").status_code == 302
    admin_dashboard = admin.get("/admin/dashboard").get_data(as_text=True)
    assert "Hasil terbaru" in admin_dashboard
    assert "Sumber Alur Uji End-to-end" in admin_dashboard
    with app.app_context():
        assert db.session.get(Sample, sample_id).status == "selesai"
