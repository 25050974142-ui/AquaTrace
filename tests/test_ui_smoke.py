import re

import pytest

from app import create_app, db
from app.models import Sample, User, WaterSource
from app.services.antrean import process_next_sample, submit_sample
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
    assert "Perangkat IoT" not in public_page
    assert "Telemetri" not in public_page
    assert 'data-graph-view-switch-host' in public_page
    assert 'id="public-network-title">Jaringan sumber air</h2>' in public_page
    assert 'class="public-filter-actions"' in public_page
    login_page = client.get("/login").get_data(as_text=True)
    register_page = client.get("/register").get_data(as_text=True)
    assert 'data-water-orb' in login_page and 'name="csrf_token"' in login_page
    assert 'data-water-orb' in register_page and 'data-password-strength' in register_page
    assert 'data-email-valid' in register_page and 'name="csrf_token"' in register_page
    landing = client.get("/")
    assert b"cdn.tailwindcss.com" not in landing.data
    assert b"aquatrace.css?v=5005" in landing.data
    assert b"visualisasi.js?v=5005" in landing.data
    assert b"app.js?v=5004" in landing.data
    assert b"live.js?v=5004" in landing.data
    assert b"gsap/3.12.5/gsap.min.js" in landing.data
    assert b"gsap/3.12.5/ScrollTrigger.min.js" in landing.data
    assert b"Plus+Jakarta+Sans" in landing.data
    assert b'id="fitur"' in landing.data and b'id="alur"' in landing.data
    assert b'data-visual="graph"' in landing.data
    assert b'data-behind-scenes="landing-network-preview"' in landing.data
    assert b"Lihat di balik layar" in landing.data
    with app.app_context():
        assert f'data-value="{WaterSource.query.count()}"'.encode() in landing.data
        assert f'data-value="{Sample.query.count()}"'.encode() in landing.data
    stylesheet = client.get("/static/css/aquatrace.css")
    assert stylesheet.status_code == 200
    assert b"--primary: #1597bb" in stylesheet.data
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
    assert "Data nyata (sumber: OSM)" in public_page
    assert "Belum ada data" in public_page
    assert "data-count-up=" in public_page
    assert "Status titik pantau" in public_page
    assert "Skor IKA AquaTrace" in public_page
    assert public_page.count("data-public-status-card") == 4
    assert "public-summary-panel" in public_page and "public-status-grid" in public_page
    assert 'id="public-network"' in public_page
    assert 'data-behind-scenes="public-network"' in public_page
    assert "Lihat di balik layar" in public_page
    assert 'data-source-filter' in public_page
    assert 'data-filter-toggle' in public_page and 'data-filter-advanced' in public_page
    assert "public-telemetry-details" not in public_page
    assert 'data-graph-view-switch-host' in public_page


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
        "/warga/terdekat",
    ]
    _get_all(client, paths)
    warga_dashboard = client.get("/warga/dashboard").get_data(as_text=True)
    assert "Halo, Test Citizen" in warga_dashboard
    assert 'data-stat="my-sources"' in warga_dashboard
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
    assert 'data-behind-scenes="citizen-queue-' in detail
    assert 'data-behind-scenes="citizen-history-' in detail
    assert detail.count("Lihat di balik layar") == 2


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
        f"/petugas/diagnosis/{sample_id}",
        "/petugas/riwayat-entri",
        f"/petugas/sumber/{source_id}/riwayat",
        "/petugas/lacak-dampak",
    ]
    _get_all(client, paths)
    dashboard = client.get("/petugas/dashboard").get_data(as_text=True)
    assert "Ringkasan pemeriksaan" in dashboard
    assert "Ruang kerja siap digunakan" not in dashboard
    assert 'data-stat="waiting"' in dashboard
    assert "Sampel terbaru" in dashboard and "Hasil terbaru" in dashboard
    assert "Telemetri" not in dashboard
    page = client.get(f"/petugas/diagnosis/{sample_id}").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    response = client.post(
        f"/petugas/diagnosis/{sample_id}",
        data={"csrf_token": token, "field": "ph", "value": "7"},
    )
    assert response.status_code == 302
    diagnosis = client.get(f"/petugas/diagnosis/{sample_id}").get_data(as_text=True)
    assert 'data-visual="stack"' in diagnosis
    assert f'data-behind-scenes="diagnosis-stack-{sample_id}"' in diagnosis
    assert "Lihat di balik layar" in diagnosis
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
            "/petugas/lacak-dampak",
            "/profil",
        ],
    )
    admin_dashboard = client.get("/admin/dashboard").get_data(as_text=True)
    assert "Perangkat IoT" not in admin_dashboard
    assert "Telemetri" not in admin_dashboard
    network_page = client.get("/admin/jaringan").get_data(as_text=True)
    assert 'data-behind-scenes="network-graph"' in network_page
    assert 'data-stat="sources"' in admin_dashboard
    assert "Sumber per wilayah" in admin_dashboard
    assert 'data-behind-scenes="region-tree"' in admin_dashboard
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
    assert styleguide.count("Lihat di balik layar") == 6


def test_styleguide_is_role_protected(app):
    client = app.test_client()
    assert client.get("/styleguide").status_code == 302
    assert _login(client, "warga@example.test").status_code == 302
    assert client.get("/styleguide").status_code == 403
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    assert client.get("/styleguide").status_code == 403
