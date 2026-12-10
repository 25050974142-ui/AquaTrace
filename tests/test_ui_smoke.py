import re

import pytest

from app import create_app, db
from app.models import (
    LabActivityLog,
    NotificationLog,
    Sample,
    TestResult,
    User,
    WaterSource,
)
from app.services.antrean import process_next_sample, submit_sample
from app.services.diagnosis import save_result
from app.services.undo import undo_latest_action
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "ui-smoke-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'ui-smoke.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        seed_database()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _login(client, email):
    response = client.get("/login")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', response.get_data(as_text=True)
    ).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "test-only-password",
        },
    )


def _get_all(client, paths):
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, (
            f"{path} returned {response.status_code}: "
            f"{response.get_data(as_text=True)[:500]}"
        )


def test_public_routes_render_without_login(app):
    client = app.test_client()
    _get_all(client, ["/", "/publik", "/login", "/register"])
    for path in (
        "/publik/telemetri",
        "/api/public/telemetry/latest",
        "/api/stream/iot",
    ):
        assert client.get(path).status_code == 404
    public_page = client.get("/publik").get_data(as_text=True)
    landing_page = client.get("/").get_data(as_text=True)
    assert ">Peta Publik</a>" in public_page
    assert ">Peta Publik</a>" in landing_page
    assert 'class="site-footer"' not in public_page
    assert 'class="site-footer"' not in landing_page
    assert "Perangkat IoT" not in public_page
    assert "Telemetri" not in public_page
    assert 'class="public-indicators-grid"' in public_page
    assert public_page.index('class="public-status-grid"') < public_page.index('class="hero-telemetry"')
    assert 'data-graph-view-switch-host' not in public_page
    assert "Jaringan sumber air" not in public_page
    assert "Belum ada sumber warga terverifikasi yang cocok" in public_page
    assert 'class="public-filter-actions form-actions"' in public_page
    assert 'href="/publik#public-network"' not in public_page
    login_page = client.get("/login").get_data(as_text=True)
    register_page = client.get("/register").get_data(as_text=True)
    for rendered_page in (public_page, landing_page, login_page, register_page):
        assert "SDG 6" not in rendered_page
        assert "Lihat di balik layar" not in rendered_page
    assert 'data-water-orb' in login_page and 'name="csrf_token"' in login_page
    assert 'data-water-orb' in register_page and 'data-password-strength' in register_page
    assert 'data-email-valid' in register_page and 'name="csrf_token"' in register_page
    landing = client.get("/")
    assert b"cdn.tailwindcss.com" not in landing.data
    assert b"aquatrace.css?v=5027" in landing.data
    assert b"visualisasi.js?v=5009" in landing.data
    assert b"app.js?v=5013" in landing.data
    assert b"live.js?v=5004" in landing.data
    assert b"cdnjs.cloudflare.com" not in landing.data
    assert b"fonts.googleapis.com" not in landing.data
    assert b"img/hero-water.png" in landing.data
    assert client.get("/static/img/hero-water.png").status_code == 200
    assert client.get("/static/img/warga-sumber-air.png").status_code == 200
    assert b"TRANSPARANSI DATA" in landing.data
    assert b"Asal data dicantumkan" in landing.data
    assert b"landing-image-frame" in landing.data
    assert b"RINGKASAN JARINGAN" not in landing.data
    assert b'aria-label="Aktif"' not in landing.data
    assert b'id="fitur"' in landing.data and b'id="alur"' in landing.data
    assert b'data-visual="graph"' not in landing.data
    assert b"Cari Kualitas Air Sekitar" in landing.data
    assert _login(client, "admin@example.test").status_code == 302
    admin_page = client.get("/admin/dashboard").get_data(as_text=True)
    assert ">Peta Publik</a>" in admin_page
    assert b"landing-status-legend" in landing.data
    assert b'href="#landing-map"' not in landing.data
    assert 'id="public-sources"' in public_page
    with app.app_context():
        assert f'data-value="{WaterSource.query.count()}"'.encode() in landing.data
        assert f'data-value="{Sample.query.count()}"'.encode() in landing.data
    stylesheet = client.get("/static/css/aquatrace.css")
    assert stylesheet.status_code == 200
    assert b"--primary: #06b6d4" in stylesheet.data
    assert b"--primary-deep: #0284c7" in stylesheet.data
    assert b"reveal-on-scroll" in stylesheet.data
    assert b"cubic-bezier(.22, 1, .36, 1)" in stylesheet.data
    assert client.get("/static/fonts/montserrat-v31-300.ttf").status_code == 200
    assert client.get("/static/fonts/jetbrains-mono-v24-400.ttf").status_code == 200
    assert client.get("/static/fonts/material-symbols-outlined-v387.ttf").status_code == 200
    graph_response = client.get("/api/public/graph")
    assert graph_response.status_code == 200
    assert all(
        {"filter_status", "ph", "tds_mgl", "measured_at"} <= node.keys()
        for node in graph_response.json["data"]["nodes"]
    )
    real_node = next(
        node
        for node in client.get("/api/public/graph").json["data"]["nodes"]
        if node["name"] == "Kali Surabaya · simpul OSM di sisi Mlirip"
    )
    assert real_node["is_simulated"] is False
    assert real_node["status"] is None
    assert real_node["status_label"] == "Belum ada data"
    public_page = client.get("/publik").get_data(as_text=True)
    assert "/static/vendor/leaflet/leaflet.css" in public_page
    assert "/static/vendor/leaflet/leaflet.js" in public_page
    assert "Perangkat sensor" not in public_page
    assert "Telemetri" not in public_page
    assert "Data peta publik" not in public_page
    assert "Data nyata (sumber: OSM)" not in public_page
    assert "Kali Surabaya · simpul OSM di sisi Mlirip" not in public_page
    assert "Menunggu uji" in public_page
    assert "data-count-up=" in public_page
    assert "Status titik pantau" in public_page
    assert "Skor IKA AquaTrace" in public_page
    assert public_page.count("data-public-status-card") == 4
    assert "public-summary-panel" in public_page and "public-status-grid" in public_page
    assert 'id="public-network"' not in public_page
    assert 'data-source-filter' in public_page
    assert 'data-filter-toggle' in public_page and 'data-filter-advanced' in public_page
    assert "public-telemetry-details" not in public_page
    assert 'data-graph-view-switch-host' not in public_page


def test_public_source_list_shows_citizen_reports_and_lab_status_only(app):
    with app.app_context():
        warga = User.query.filter_by(email="warga@example.test").one()
        reported_source = WaterSource(
            nama="Mata Air Laporan Warga",
            tipe="mata_air",
            status_verifikasi="terverifikasi",
            sumber_data="laporan",
            dibuat_oleh=warga.id,
        )
        osm_source = WaterSource(
            nama="Simpul OSM Lama",
            tipe="sungai",
            status_verifikasi="terverifikasi",
            sumber_data="osm",
        )
        admin_report = WaterSource(
            nama="Sumber Laporan Admin",
            tipe="mata_air",
            status_verifikasi="terverifikasi",
            sumber_data="laporan",
            dibuat_oleh=User.query.filter_by(email="admin@example.test").one().id,
        )
        db.session.add_all([reported_source, osm_source, admin_report])
        db.session.flush()
        db.session.add(
            TestResult(
                source_id=reported_source.id,
                ph=4.0,
                kekeruhan_ntu=40,
                tds_mgl=900,
                sisa_klorin_mgl=0.1,
                vonis="TIDAK_LAYAK",
                jejak_keputusan="Hasil uji terverifikasi",
                review_status="tervalidasi_internal",
            )
        )
        db.session.commit()

    public_page = app.test_client().get("/publik").get_data(as_text=True)

    assert "Mata Air Laporan Warga" in public_page
    assert "LAPORAN WARGA" in public_page
    assert "Tidak layak" in public_page
    assert "Simpul OSM Lama" not in public_page
    assert "Sumber Laporan Admin" not in public_page


def test_warga_source_search_shows_citizen_reports_not_osm(app):
    with app.app_context():
        warga = User.query.filter_by(email="warga@example.test").one()
        db.session.add_all(
            [
                WaterSource(
                    nama="Laporan Warga Menunggu",
                    tipe="mata_air",
                    status_verifikasi="menunggu",
                    sumber_data="laporan",
                    dibuat_oleh=warga.id,
                ),
                WaterSource(
                    nama="Simpul OSM Tidak Relevan",
                    tipe="sungai",
                    status_verifikasi="terverifikasi",
                    sumber_data="osm",
                ),
            ]
        )
        db.session.commit()

    client = app.test_client()
    assert _login(client, "warga@example.test").status_code == 302
    response = client.get("/warga/cari-sumber")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Laporan Warga Menunggu" in page
    assert "Simpul OSM Tidak Relevan" not in page
    assert "Kali Surabaya · simpul OSM di sisi Mlirip" not in page


def test_warga_routes_render_and_visual_apis_are_present(app):
    client = app.test_client()
    assert _login(client, "warga@example.test").status_code == 302
    with app.app_context():
        warga = User.query.filter_by(email="warga@example.test").one()
        source = WaterSource.query.filter_by(dibuat_oleh=warga.id).first()
        if source is None:
            source = WaterSource.query.order_by(WaterSource.id).first()
        sample = Sample.query.filter_by(diajukan_oleh=warga.id).first()
        if sample is None:
            sample = submit_sample(source.id, warga.id)
        source_id = source.id
        sample_id = sample.id
    paths = [
        "/warga/dashboard",
        "/warga/sumber/baru",
        "/warga/sampel/baru",
        f"/warga/sampel/{sample_id}",
        f"/warga/sumber/{source_id}/riwayat",
    ]
    _get_all(client, paths)
    assert client.get("/warga/terdekat").status_code == 404
    warga_dashboard = client.get("/warga/dashboard").get_data(as_text=True)
    assert "Halo, Test Citizen" in warga_dashboard
    assert 'data-stat="my-sources"' in warga_dashboard
    assert "Terdekat" not in warga_dashboard
    assert "Sampel saya" in warga_dashboard
    report_form = client.get("/warga/sumber/baru").get_data(as_text=True)
    assert 'enctype="multipart/form-data"' in report_form
    assert 'data-geolocation-button' in report_form
    assert 'data-source-location-map' in report_form
    assert 'data-photo-compression' in report_form
    assert 'data-photo-compression-status' in report_form
    assert 'Simpan sumber dan ajukan sampel' in report_form
    assert 'name="foto"' in report_form
    detail = client.get(f"/warga/sampel/{sample_id}").get_data(as_text=True)
    assert 'data-visual="queue"' in detail
    assert 'data-visual="linked-list"' in detail
    assert "Lihat di balik layar" not in detail
    assert 'data-sample-stepper' in detail
    assert 'data-track-step=' in detail


def test_staff_routes_render_with_api_backed_visualizations(app):
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    with app.app_context():
        sample = Sample.query.filter_by(status="diproses").first()
        if sample is None:
            sample = process_next_sample()
        assert sample is not None
        sample_id = sample.id
        source_id = sample.source_id
    paths = [
        "/petugas/dashboard",
        "/petugas/antrean",
        "/petugas/pemeriksaan",
        "/petugas/hasil",
        "/petugas/riwayat-pemeriksaan",
        f"/petugas/diagnosis/{sample_id}",
        "/petugas/riwayat-entri",
        f"/petugas/sumber/{source_id}/riwayat",
        "/admin/simulasi-iot",
    ]
    _get_all(client, paths)
    assert client.get("/petugas/lacak-dampak").status_code == 404
    dashboard = client.get("/petugas/dashboard").get_data(as_text=True)
    assert "Ringkasan pemeriksaan" in dashboard
    assert "Ruang kerja siap digunakan" not in dashboard
    assert 'data-stat="waiting"' in dashboard
    assert 'data-stat="review-waiting"' in dashboard
    assert "Sampel terbaru" in dashboard and "Hasil terbaru" in dashboard
    assert "Hasil pemeriksaan tersimpan" in dashboard
    assert "review internal" in dashboard
    assert "Telemetri" not in dashboard
    assert "Pantau pekerjaan tertunda dan hasil terbaru" in dashboard
    staff_layout_page = client.get("/admin/simulasi-iot").get_data(as_text=True)
    assert "Simulasi sensor" in staff_layout_page
    assert "SIMULASI SENSOR · NILAI CONTOH" in staff_layout_page
    for section in (
        "RINGKASAN",
        "ALUR PENGUJIAN",
        "ANALISIS &amp; SIMULASI",
        "ARSIP DATA",
    ):
        assert section in staff_layout_page
    assert 'class="field-group iot-reading-field"' in staff_layout_page
    queue_page = client.get("/petugas/antrean").get_data(as_text=True)
    assert "PETUGAS LAB · ANTREAN UJI" in queue_page
    assert "Daftar Sampel Menunggu Uji" in queue_page
    assert (
        "Sampel diurutkan otomatis berdasarkan prioritas dan waktu masuk."
        in queue_page
    )
    assert 'class="field-group lab-filter-field"' in queue_page
    assert 'class="form-actions lab-filter-actions"' in queue_page
    assert "QUEUE" not in queue_page and "FIFO" not in queue_page
    activity_page = client.get("/petugas/riwayat-pemeriksaan").get_data(
        as_text=True
    )
    assert "PETUGAS LAB · RIWAYAT AKTIVITAS" in activity_page
    assert (
        "Seluruh riwayat pemeriksaan dan perubahan data tersimpan otomatis di sini."
        in activity_page
    )
    assert 'class="field-group lab-filter-field"' in activity_page
    empty_results = client.get("/petugas/hasil?q=__no_matching_result__").get_data(
        as_text=True
    )
    assert "Hasil tidak ditemukan" in empty_results
    assert "Lacak dampak" not in staff_layout_page
    page = client.get(f"/petugas/diagnosis/{sample_id}").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    response = client.post(
        f"/petugas/diagnosis/{sample_id}",
        data={"csrf_token": token, "field": "ph", "value": "7"},
    )
    assert response.status_code == 302
    diagnosis = client.get(f"/petugas/diagnosis/{sample_id}").get_data(as_text=True)
    assert 'data-visual="stack"' in diagnosis
    assert "Lihat di balik layar" not in diagnosis
    stack = client.get(f"/api/stack/diagnosis/{sample_id}")
    assert stack.status_code == 200
    assert stack.json["data"]["items"] == [{"field": "ph", "value": 7.0}]
    assert 'data-visual="decision-tree"' not in diagnosis
def test_admin_routes_and_styleguide_render_with_visualization_apis(app):
    client = app.test_client()
    assert _login(client, "admin@example.test").status_code == 302
    _get_all(
        client,
        [
            "/admin/dashboard",
            "/admin/jaringan",
            "/styleguide",
            "/petugas/dashboard",
            "/petugas/antrean",
            "/petugas/riwayat-entri",
            "/profil",
        ],
    )
    admin_dashboard = client.get("/admin/dashboard").get_data(as_text=True)
    assert "Lacak dampak" not in admin_dashboard
    assert client.get("/petugas/lacak-dampak").status_code == 404
    assert "Perangkat IoT" not in admin_dashboard
    assert "Telemetri" not in admin_dashboard
    network_page = client.get("/admin/jaringan").get_data(as_text=True)
    assert "Lihat di balik layar" not in network_page
    assert 'data-stat="sources"' in admin_dashboard
    assert 'data-stat="users"' in admin_dashboard
    assert 'data-stat="regions"' in admin_dashboard
    assert 'data-stat="samples"' in admin_dashboard
    assert 'data-stat="completed"' in admin_dashboard
    assert 'data-stat="alerts"' in admin_dashboard
    assert "Verifikasi sumber air" in admin_dashboard
    assert "STATUS PERANGKAT" in admin_dashboard
    assert "Audit aktivitas" in admin_dashboard
    assert "Sumber per wilayah" in admin_dashboard
    assert "Lihat di balik layar" not in admin_dashboard
    assert "Sampel terbaru" in admin_dashboard
    assert 'data-visual="ika-analytics"' in admin_dashboard
    assert 'data-analytics-filters' in admin_dashboard
    styleguide = client.get("/styleguide").get_data(as_text=True)
    for visual in (
        "queue",
        "stack",
        "linked-list",
        "decision-tree",
        "region-tree",
        "graph",
    ):
        assert f'data-visual="{visual}"' in styleguide
    assert "Lihat di balik layar" not in styleguide


def test_map_tile_policy_and_admin_management_workspaces(app):
    client = app.test_client()
    public = client.get("/publik")
    policy = public.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy
    assert "style-src 'self' 'unsafe-inline'" in policy
    assert (
        "img-src 'self' data: blob: https://tile.openstreetmap.org"
    ) in policy
    assert "connect-src 'self' https://tile.openstreetmap.org" in policy
    assert "/static/js/map_tiles.js" in public.get_data(as_text=True)
    assert 'rel="icon"' in public.get_data(as_text=True)
    favicon = client.get("/favicon.ico", follow_redirects=True)
    assert favicon.status_code == 200
    assert favicon.mimetype == "image/svg+xml"
    graph_nodes = client.get("/api/public/graph").json["data"]["nodes"]
    assert all(
        {"type", "source_url", "lat", "lng"} <= node.keys()
        for node in graph_nodes
    )

    assert _login(client, "admin@example.test").status_code == 302
    dashboard = client.get("/admin/dashboard").get_data(as_text=True)
    assert 'class="admin-kpi-grid"' in dashboard
    assert "Tindakan cepat" in dashboard and "Prioritas terbaru" in dashboard
    assert dashboard.count('class="metric-card"') >= 4
    assert dashboard.count('class="staff-nav-heading"') == 5
    assert "RIWAYAT &amp; SIMULASI" in dashboard
    assert "AUDIT &amp; ALAT" in dashboard

    source_page = client.get("/admin/sumber-air").get_data(as_text=True)
    assert 'data-coordinate-picker' in source_page
    assert 'id="new-source-lat"' in source_page and 'id="new-source-lng"' in source_page
    assert 'class="admin-data-table"' in source_page
    for path in ("/admin/pengguna", "/admin/wilayah"):
        page = client.get(path).get_data(as_text=True)
        assert 'data-admin-table-filter' in page
        assert 'class="admin-data-table"' in page
    diagnosis = client.get("/admin/diagnosis").get_data(as_text=True)
    assert 'data-admin-table-filter' in diagnosis
    assert "Riwayat perubahan" in diagnosis
    network_page = client.get("/admin/jaringan").get_data(as_text=True)
    assert "Jaringan Hulu-Hilir" in network_page
    assert "Garis menunjukkan koneksi yang dicatat" in network_page
    assert "bukan jalur sungai terverifikasi" in network_page
    assert 'data-visual="graph"' in network_page


def test_styleguide_is_role_protected(app):
    client = app.test_client()
    assert client.get("/styleguide").status_code == 302
    assert _login(client, "warga@example.test").status_code == 302
    assert client.get("/styleguide").status_code == 403
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    assert client.get("/styleguide").status_code == 403


def test_internal_result_review_requires_a_different_staff_member(app):
    with app.app_context():
        lab = User.query.filter_by(role="petugas_lab").one()
        admin = User.query.filter_by(role="admin").one()
        results = (
            TestResult.query.filter(TestResult.sumber_data != "publikasi")
            .order_by(TestResult.id)
            .limit(2)
            .all()
        )
        assert len(results) == 2
        first_id, second_id = results[0].id, results[1].id
        results[1].diuji_oleh = admin.id
        db.session.commit()
        assert results[0].diuji_oleh == lab.id

    lab_client = app.test_client()
    assert _login(lab_client, "petugas@example.test").status_code == 302
    result_page = lab_client.get(f"/petugas/hasil?q={first_id}")
    assert result_page.status_code == 200
    assert b"Anda adalah pemeriksa hasil ini" in result_page.data
    token = re.search(
        r'name="csrf_token" value="([^"]+)"',
        result_page.get_data(as_text=True),
    ).group(1)
    rejected = lab_client.post(
        f"/petugas/hasil/{first_id}/telaah",
        data={"csrf_token": token, "review_status": "tervalidasi_internal"},
    )
    assert rejected.status_code == 302
    with app.app_context():
        assert db.session.get(TestResult, first_id).review_status == "menunggu_telaah"

    admin_client = app.test_client()
    assert _login(admin_client, "admin@example.test").status_code == 302
    result_page = admin_client.get(f"/petugas/hasil?q={first_id}")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"',
        result_page.get_data(as_text=True),
    ).group(1)
    approved = admin_client.post(
        f"/petugas/hasil/{first_id}/telaah",
        data={"csrf_token": token, "review_status": "tervalidasi_internal"},
    )
    assert approved.status_code == 302
    with app.app_context():
        first = db.session.get(TestResult, first_id)
        assert first.review_status == "tervalidasi_internal"
        assert first.reviewer.role == "admin"

    second_page = lab_client.get(f"/petugas/hasil?q={second_id}")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"',
        second_page.get_data(as_text=True),
    ).group(1)
    missing_note = lab_client.post(
        f"/petugas/hasil/{second_id}/telaah",
        data={
            "csrf_token": token,
            "review_status": "perlu_pemeriksaan_ulang",
        },
    )
    assert missing_note.status_code == 302
    with app.app_context():
        assert db.session.get(TestResult, second_id).review_status == "menunggu_telaah"

    repeated = lab_client.post(
        f"/petugas/hasil/{second_id}/telaah",
        data={
            "csrf_token": token,
            "review_status": "perlu_pemeriksaan_ulang",
            "review_note": "Periksa ulang hasil pengukuran.",
        },
    )
    assert repeated.status_code == 302
    with app.app_context():
        second = db.session.get(TestResult, second_id)
        assert second.review_status == "perlu_pemeriksaan_ulang"
        assert second.review_note == "Periksa ulang hasil pengukuran."
        assert LabActivityLog.query.filter_by(event_type="hasil_diteliti").count() == 2
        assert NotificationLog.query.filter_by(event_type="lab_result_recheck").count() > 0


def test_lab_activity_log_survives_undo_and_records_sample_workflow(app):
    with app.app_context():
        lab = User.query.filter_by(role="petugas_lab").one()
        warga = User.query.filter_by(role="warga").one()
        source = WaterSource.query.order_by(WaterSource.id).first()
        submitted = submit_sample(source.id, warga.id)
        submitted_id = submitted.id
        started = process_next_sample(actor_id=lab.id)
        assert started is not None
        result = save_result(
            started.id,
            lab.id,
            {
                "ph": 7.0,
                "kekeruhan_ntu": 1.0,
                "tds_mgl": 100.0,
                "sisa_klorin_mgl": 0.3,
            },
        )
        result_id = result.id
        undo_latest_action(lab.id)

        assert LabActivityLog.query.filter_by(
            event_type="sampel_diajukan", sample_id=submitted_id
        ).count() == 1
        assert NotificationLog.query.filter_by(
            event_type="sample_waiting", channel="in_app"
        ).count() >= 2
        assert LabActivityLog.query.filter_by(
            event_type="pemeriksaan_dimulai", sample_id=started.id, actor_id=lab.id
        ).count() == 1
        saved = LabActivityLog.query.filter_by(
            event_type="hasil_disimpan",
            sample_id=started.id,
        ).one()
        assert str(result_id) in saved.summary
        undone = LabActivityLog.query.filter_by(
            event_type="hasil_diurungkan", sample_id=started.id
        ).one()
        assert str(result_id) in undone.summary
        assert TestResult.query.filter_by(id=result_id).one_or_none() is None

    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    activity_page = client.get(
        f"/petugas/riwayat-pemeriksaan?q={started.id}&event_type=hasil_diurungkan"
    )
    assert activity_page.status_code == 200
    assert b"Undo hasil" in activity_page.data
    assert f"#{started.id}".encode() in activity_page.data
