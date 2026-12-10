import json
import re

import pytest
from flask import g, get_flashed_messages

from app import create_app, db
from app.config import thresholds
from app.models import (
    DiagnosisThresholdConfig,
    Region,
    RiverEdge,
    Sample,
    SystemAuditLog,
    TestResult,
    User,
    WaterSource,
)
from app.services.diagnosis import evaluate_measurements, get_active_thresholds
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "admin-management-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'admin-management.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        seed_database()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _login(client, email="admin@example.test"):
    page = client.get("/login")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)
    ).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "test-only-password",
        },
    )


def _csrf(client, path):
    page = client.get(path)
    match = re.search(
        r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)
    )
    assert match
    return match.group(1)


def test_admin_iot_simulation_evaluates_without_persisting(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    page = client.get("/admin/simulasi-iot")
    assert page.status_code == 200
    page_html = page.get_data(as_text=True)
    assert "Simulasi pembacaan sensor" in page_html
    assert "PENGOLAH DATA" in page_html
    assert "PENGIRIM DATA" in page_html
    assert "ALUR SIMULASI · BUKAN PERANGKAT AKTUAL" in page_html

    token = _csrf(client, "/admin/simulasi-iot")
    checked = client.post(
        "/admin/simulasi-iot",
        data={
            "csrf_token": token,
            "ph": "7.2",
            "kekeruhan_ntu": "1.5",
            "tds_mgl": "180",
            "sisa_klorin_mgl": "0.3",
        },
    )
    assert checked.status_code == 200
    assert "BERSIH" in checked.get_data(as_text=True)

    invalid = client.post(
        "/admin/simulasi-iot",
        data={
            "csrf_token": token,
            "ph": "15",
            "kekeruhan_ntu": "1",
            "tds_mgl": "180",
            "sisa_klorin_mgl": "0.3",
        },
    )
    assert invalid.status_code == 200
    assert "Nilai harus antara" in invalid.get_data(as_text=True)


def test_admin_user_management_enforces_self_and_last_admin_protection(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        admin_id = User.query.filter_by(role="admin").one().id
        warga_id = User.query.filter_by(role="warga").one().id

    token = _csrf(client, "/admin/pengguna")
    self_demotion = client.post(
        f"/admin/pengguna/{admin_id}",
        data={"csrf_token": token, "role": "warga", "aktif": "true"},
        follow_redirects=True,
    )
    assert "tidak dapat menurunkan role" in self_demotion.get_data(as_text=True)
    self_deactivation = client.post(
        f"/admin/pengguna/{admin_id}",
        data={"csrf_token": token, "role": "admin", "aktif": "false"},
        follow_redirects=True,
    )
    assert "tidak dapat menurunkan role" in self_deactivation.get_data(as_text=True)

    updated = client.post(
        f"/admin/pengguna/{warga_id}",
        data={"csrf_token": token, "role": "petugas_lab", "aktif": "false"},
        follow_redirects=True,
    )
    assert "berhasil diperbarui" in updated.get_data(as_text=True)
    with app.app_context():
        user = db.session.get(User, warga_id)
        assert user.role == "petugas_lab"
        assert user.aktif is False


def test_admin_source_search_shows_labeled_filters_and_grouped_actions(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    response = client.get("/admin/sumber-air")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    for label_markup in (
        '<label class="" for="source-search-query">Cari sumber</label>',
        '<label class="" for="source-status-filter">Status kualitas</label>',
        '<label for="source-verification-status">Status verifikasi</label>',
    ):
        assert label_markup in page

    actions = page.index('<div class="actions form-actions admin-source-filter-actions">')
    advanced_toggle = page.index("data-source-advanced-toggle", actions)
    apply_filter = page.index(">Terapkan</button>", advanced_toggle)
    reset_filter = page.index(">Reset</a>", apply_filter)
    actions_end = page.index("</div>", reset_filter)
    main_row_end = page.index("</div>", actions_end + len("</div>"))
    advanced_panel = page.index(
        'id="source-filter-advanced" class="admin-filter-disclosure-panel source-filter-advanced-row"',
        main_row_end,
    )
    assert actions < advanced_toggle < apply_filter < reset_filter < actions_end < main_row_end < advanced_panel
    assert 'class="button button-secondary" href="/admin/sumber-air">Reset</a>' in page


def test_admin_can_delete_citizen_and_staff_without_losing_related_records(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        citizen = User.query.filter_by(role="warga").one()
        staff = User.query.filter_by(role="petugas_lab").one()
        source_id = WaterSource.query.filter_by(dibuat_oleh=citizen.id).first().id
        sample_id = Sample.query.filter_by(diajukan_oleh=citizen.id).first().id
        result_id = TestResult.query.filter_by(diuji_oleh=staff.id).first().id
        citizen_id = citizen.id
        staff_id = staff.id

    token = _csrf(client, "/admin/pengguna")
    page = client.get("/admin/pengguna").get_data(as_text=True)
    assert (
        "onsubmit=\"return confirm('Hapus akun ini? Tindakan ini tidak dapat dibatalkan.')\""
        in page
    )
    assert ">Hapus</button>" in page
    assert "RIWAYAT &amp; SIMULASI" in page
    assert "AUDIT &amp; ALAT" in page
    assert 'href="/publik"' in page and ">Peta Publik</a>" in page

    for user_id in (citizen_id, staff_id):
        response = client.post(
            f"/admin/pengguna/{user_id}/hapus",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        assert "Akun berhasil dihapus" in response.get_data(as_text=True)

    with app.app_context():
        assert db.session.get(User, citizen_id) is None
        assert db.session.get(User, staff_id) is None
        assert db.session.get(WaterSource, source_id).dibuat_oleh is None
        assert db.session.get(Sample, sample_id).diajukan_oleh is None
        assert db.session.get(TestResult, result_id).diuji_oleh is None
        for user_id in (citizen_id, staff_id):
            audit = SystemAuditLog.query.filter_by(
                action="hapus", entity_type="pengguna", entity_id=str(user_id)
            ).one()
            assert audit.actor_id is not None


def test_admin_cannot_delete_self_or_last_active_admin(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        current_admin = User.query.filter_by(email="admin@example.test").one()
        current_admin_id = current_admin.id

    token = _csrf(client, "/admin/pengguna")
    own_account = client.post(
        f"/admin/pengguna/{current_admin_id}/hapus",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert "Akun yang sedang digunakan tidak dapat dihapus" in own_account.get_data(
        as_text=True
    )

    with app.app_context():
        current_admin = db.session.get(User, current_admin_id)
        current_admin.aktif = False
        last_active_admin = User(
            nama="Admin Aktif",
            email="active-admin@example.test",
            password_hash="not-used",
            role="admin",
            aktif=True,
        )
        db.session.add(last_active_admin)
        db.session.commit()
        last_active_admin_id = last_active_admin.id

    with app.test_request_context(
        f"/admin/pengguna/{last_active_admin_id}/hapus", method="POST"
    ):
        g.user = db.session.get(User, current_admin_id)
        blocked = app.view_functions["admin.hapus_pengguna"](last_active_admin_id)
        assert blocked.status_code == 302
        assert any(
            "Admin aktif terakhir tidak dapat dihapus" in message
            for message in get_flashed_messages()
        )
        assert db.session.get(User, last_active_admin_id) is not None


def test_admin_region_crud_validates_parent_child_and_restricts_delete(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    token = _csrf(client, "/admin/wilayah")
    with app.app_context():
        province_id = Region.query.filter_by(
            nama="Jawa Timur", level="provinsi"
        ).one().id

    created = client.post(
        "/admin/wilayah",
        data={
            "csrf_token": token,
            "nama": "Kabupaten Uji",
            "level": "kabupaten",
            "parent_id": str(province_id),
        },
        follow_redirects=True,
    )
    assert "berhasil ditambahkan" in created.get_data(as_text=True)
    with app.app_context():
        county_id = Region.query.filter_by(nama="Kabupaten Uji").one().id

    invalid_parent = client.post(
        "/admin/wilayah",
        data={
            "csrf_token": token,
            "nama": "Kecamatan Tidak Valid",
            "level": "kecamatan",
            "parent_id": str(province_id),
        },
        follow_redirects=True,
    )
    assert "tidak sesuai dengan induknya" in invalid_parent.get_data(as_text=True)
    blocked_delete = client.post(
        f"/admin/wilayah/{province_id}/hapus",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert "memiliki anak atau sumber air" in blocked_delete.get_data(as_text=True)

    edit = client.post(
        f"/admin/wilayah/{county_id}/ubah",
        data={
            "csrf_token": token,
            "nama": "Kabupaten Diperbarui",
            "level": "kabupaten",
            "parent_id": str(province_id),
        },
        follow_redirects=True,
    )
    assert "berhasil diperbarui" in edit.get_data(as_text=True)
    with app.app_context():
        assert Region.query.filter_by(nama="Kabupaten Diperbarui").one()
        county_id = Region.query.filter_by(nama="Kabupaten Diperbarui").one().id
    removed = client.post(
        f"/admin/wilayah/{county_id}/hapus",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert "berhasil dihapus" in removed.get_data(as_text=True)


def test_admin_source_crud_validates_coordinates_and_restricts_referenced_delete(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    token = _csrf(client, "/admin/sumber-air")
    with app.app_context():
        region_id = Region.query.filter_by(level="provinsi").first().id
        protected_source_id = WaterSource.query.filter(
            WaterSource.samples.any()
        ).first().id

    invalid_coordinates = client.post(
        "/admin/sumber-air",
        data={
            "csrf_token": token,
            "nama": "Koordinat invalid",
            "tipe": "sumur",
            "region_id": str(region_id),
            "lat": "91",
            "lng": "100",
            "status_terakhir": "belum_diuji",
        },
        follow_redirects=True,
    )
    assert "rentang yang valid" in invalid_coordinates.get_data(as_text=True)

    created = client.post(
        "/admin/sumber-air",
        data={
            "csrf_token": token,
            "nama": "Sumber Admin Baru",
            "tipe": "mata_air",
            "region_id": str(region_id),
            "lat": "-7.25",
            "lng": "112.75",
            "status_terakhir": "belum_diuji",
        },
        follow_redirects=True,
    )
    assert "berhasil ditambahkan" in created.get_data(as_text=True)
    with app.app_context():
        source = WaterSource.query.filter_by(nama="Sumber Admin Baru").one()
        source_id = source.id
        assert source.lat == -7.25
        assert source.lng == 112.75

    updated = client.post(
        f"/admin/sumber-air/{source_id}/ubah",
        data={
            "csrf_token": token,
            "nama": "Sumber Admin Diperbarui",
            "tipe": "sungai",
            "region_id": "",
            "lat": "",
            "lng": "",
            "status_terakhir": "WASPADA",
        },
        follow_redirects=True,
    )
    assert "berhasil diperbarui" in updated.get_data(as_text=True)
    with app.app_context():
        source = db.session.get(WaterSource, source_id)
        assert source.status_terakhir == "WASPADA"
        assert source.lat is None and source.lng is None

    blocked = client.post(
        f"/admin/sumber-air/{protected_source_id}/hapus",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert "tidak dapat dihapus" in blocked.get_data(as_text=True)
    removed = client.post(
        f"/admin/sumber-air/{source_id}/hapus",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert "berhasil dihapus" in removed.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(WaterSource, source_id) is None


def test_admin_dashboard_shows_global_counts_and_source_verification_monitor(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        expected = {
            "users": User.query.count(),
            "regions": Region.query.count(),
            "sources": WaterSource.query.count(),
            "samples": Sample.query.count(),
        }

    page = client.get("/admin/dashboard")
    assert page.status_code == 200
    page_html = page.get_data(as_text=True)
    for metric, count in expected.items():
        assert f'data-stat="{metric}" data-value="{count}"' in page_html
    assert "Notifikasi belum dibaca" in page_html
    assert "Verifikasi sumber air" in page_html
    assert "Data langsung dari perangkat belum aktif" in page_html


def test_admin_audit_records_source_location_origin_and_verification_changes(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        region_id = Region.query.filter_by(level="provinsi").first().id
        source = WaterSource(
            nama="Sumber OSM menunggu",
            tipe="sungai",
            region_id=region_id,
            lat=-7.2,
            lng=112.7,
            status_verifikasi="menunggu",
            status_terakhir="belum_diuji",
            sumber_data="osm",
            referensi="way/12345",
        )
        db.session.add(source)
        db.session.commit()
        source_id = source.id

    token = _csrf(client, "/admin/sumber-air")
    updated = client.post(
        f"/admin/sumber-air/{source_id}/ubah",
        data={
            "csrf_token": token,
            "nama": "Sumber OSM terkoreksi",
            "tipe": "sungai",
            "region_id": str(region_id),
            "lat": "-7.25",
            "lng": "112.75",
            "status_terakhir": "belum_diuji",
            "sumber_data": "osm",
            "referensi": "way/12345; diperiksa admin",
        },
        follow_redirects=True,
    )
    assert updated.status_code == 200
    verified = client.post(
        f"/admin/sumber-air/{source_id}/verifikasi",
        data={"csrf_token": token, "aksi": "verifikasi"},
        follow_redirects=True,
    )
    assert verified.status_code == 200

    with app.app_context():
        entries = (
            SystemAuditLog.query.filter_by(
                entity_type="sumber_air", entity_id=str(source_id)
            )
            .order_by(SystemAuditLog.id)
            .all()
        )
        assert len(entries) == 2
        before = json.loads(entries[0].before_json)
        after = json.loads(entries[0].after_json)
        assert before["lat"] == -7.2
        assert after["lat"] == -7.25
        assert after["referensi"] == "way/12345; diperiksa admin"
        assert entries[1].before_json == '{"status_verifikasi": "menunggu"}'
        assert entries[1].after_json == '{"status_verifikasi": "terverifikasi"}'

    audit_page = client.get("/admin/audit")
    assert audit_page.status_code == 200
    assert "Sumber OSM terkoreksi" in audit_page.get_data(as_text=True)
    assert "way/12345; diperiksa admin" in audit_page.get_data(as_text=True)


def test_admin_threshold_updates_are_versioned_and_used_by_diagnosis_and_api(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        fallback = get_active_thresholds()
        assert fallback["PH_MIN"] == thresholds.PH_MIN
        assert DiagnosisThresholdConfig.query.count() == 0

    token = _csrf(client, "/admin/diagnosis")
    values = {
        "csrf_token": token,
        "ph_min": "7",
        "ph_max": "8",
        "kekeruhan_max_ntu": "4",
        "tds_max_mgl": "400",
        "sisa_klorin_min_mgl": "0.2",
        "sisa_klorin_max_mgl": "0.5",
        "catatan": "Konfigurasi uji",
    }
    saved = client.post("/admin/diagnosis", data=values, follow_redirects=True)
    assert "versi baru" in saved.get_data(as_text=True)
    with app.app_context():
        active = get_active_thresholds()
        assert active["PH_MIN"] == 7
        assert active["PH_MAX"] == 8
        assert evaluate_measurements(
            {
                "ph": 6.8,
                "kekeruhan_ntu": 1,
                "tds_mgl": 100,
                "sisa_klorin_mgl": 0.3,
            }
        )[0] == "TIDAK_LAYAK"

    api_result = client.get(
        "/api/tree/decision?ph=6.8&kekeruhan_ntu=1&tds_mgl=100&sisa_klorin_mgl=0.3"
    )
    assert api_result.status_code == 200
    assert api_result.json["data"]["thresholds"]["ph_min"] == 7
    assert api_result.json["data"]["evaluation"]["verdict"] == "TIDAK_LAYAK"

    second_token = _csrf(client, "/admin/diagnosis")
    second = client.post(
        "/admin/diagnosis",
        data={**values, "csrf_token": second_token, "ph_min": "6.9"},
        follow_redirects=True,
    )
    assert "versi baru" in second.get_data(as_text=True)
    invalid_token = _csrf(client, "/admin/diagnosis")
    invalid = client.post(
        "/admin/diagnosis",
        data={**values, "csrf_token": invalid_token, "ph_min": "9"},
        follow_redirects=True,
    )
    assert "di luar rentang fisik" in invalid.get_data(as_text=True)
    with app.app_context():
        assert DiagnosisThresholdConfig.query.count() == 2
        assert DiagnosisThresholdConfig.query.order_by(
            DiagnosisThresholdConfig.id.desc()
        ).first().updated_by == User.query.filter_by(role="admin").one().id
    page = client.get("/admin/diagnosis").get_data(as_text=True)
    assert "Konfigurasi uji" in page
    assert "Riwayat perubahan" in page


def test_admin_management_routes_require_admin_role(app):
    client = app.test_client()
    assert client.get("/admin/pengguna").status_code == 302
    assert _login(client, "warga@example.test").status_code == 302
    for path in ("/admin/pengguna", "/admin/wilayah", "/admin/sumber-air", "/admin/diagnosis"):
        assert client.get(path).status_code == 403


def test_admin_source_delete_checks_river_edges(app):
    client = app.test_client()
    assert _login(client).status_code == 302
    with app.app_context():
        edge = RiverEdge.query.first()
        source_id = edge.source_from.id
    token = _csrf(client, "/admin/sumber-air")
    response = client.post(
        f"/admin/sumber-air/{source_id}/hapus",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert "tidak dapat dihapus" in response.get_data(as_text=True)
